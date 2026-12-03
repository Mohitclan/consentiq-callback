"""AdkLiveBackend – the WP1 voice agent behind the /ws/call bridge (protocol: app/ui/PROTOCOL.md).

ADK `Runner.run_live` + LiveRequestQueue drive one Gemini Live native-audio session per call:
  customer PCM16 16 kHz → LiveRequestQueue.send_realtime → Gemini Live (ADK runs the tools) → events →
  agent PCM16 24 kHz, captions, tool ticker, state rail, latency, token usage → browser / simulator.
Senior pacing = longer end-of-speech silence window + low end-of-speech sensitivity; barge-in = forward
`interrupted` so the client flushes playback. After the call: rules in code + post-call Flash check.
"""
from __future__ import annotations

import asyncio
import os
from typing import Any, AsyncIterator

from app.ui.backends import Backend

from . import post_call, settings
from .agent import KICKOFF, build_agent

APP = "consentiq_voice"
STATE_BY_TOOL = {"verify_soft": "IDENTITY", "record_belief": "DISCOVERY", "get_policy_facts": "CORRECTION",
                 "book_callback": "CLOSE", "free_look_status": "CLOSE", "end_call": "CLOSE"}


def _patch_adk_audio() -> None:
    """ADK 2.15 sends 2.5-model audio as legacy `media` chunks, which current native-audio models can reject
    ("CONTENT_TYPE_AUDIO is not supported for this model configuration"). Always use `audio=` for audio blobs."""
    from google.adk.models.gemini_llm_connection import GeminiLlmConnection
    from google.genai import types

    if getattr(GeminiLlmConnection.send_realtime, "_consentiq", False):
        return
    original = GeminiLlmConnection.send_realtime

    async def send_realtime(self, input):  # noqa: A002 – ADK's parameter name
        if isinstance(input, types.Blob) and (input.mime_type or "").startswith("audio/"):
            await self._gemini_session.send_realtime_input(audio=input)
            return
        await original(self, input)

    send_realtime._consentiq = True
    GeminiLlmConnection.send_realtime = send_realtime


def end_sensitivity():
    """VOICE_END_SENSITIVITY=high (default) | low. Senior pacing comes from the silence window; LOW sensitivity on
    top of it kept the turn open forever in testing (the agent never replied)."""
    from google.genai import types

    want = os.environ.get("VOICE_END_SENSITIVITY", "high").lower()
    return types.EndSensitivity.END_SENSITIVITY_LOW if want == "low" else types.EndSensitivity.END_SENSITIVITY_HIGH


def run_config(silence_ms: int):
    from google.adk.agents import RunConfig
    from google.adk.agents.run_config import StreamingMode
    from google.genai import types

    return RunConfig(
        streaming_mode=StreamingMode.BIDI,
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=settings.voice_name()))),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                silence_duration_ms=silence_ms,                                   # senior pacing
                end_of_speech_sensitivity=end_sensitivity(),
                prefix_padding_ms=300)),
        # Long, chatty calls: keep the session alive past the context limit (cost lever, see README).
        context_window_compression=types.ContextWindowCompressionConfig(
            trigger_tokens=int(os.environ.get("VOICE_COMPRESS_AT", "24000")),
            sliding_window=types.SlidingWindow(target_tokens=int(os.environ.get("VOICE_COMPRESS_TO", "12000")))),
    )


import logging

log = logging.getLogger("voice")


class AdkLiveBackend(Backend):
    name = "adk_live"
    mock = False

    def __init__(self, *a: Any, **kw: Any) -> None:
        super().__init__(*a, **kw)
        self.transcript: list[dict[str, str]] = []
        self.end_requested = asyncio.Event()
        self.hung_up = asyncio.Event()
        self.interruptions = 0
        self.started = False  # the agent has produced audio or run a tool (too late to retry the session silently)
        self.turn_end_t = 0.0  # perf_counter when our VAD heard the customer stop (for the "not answering" watchdog)
        self.last_audio_t = 0.0  # perf_counter of the last agent audio chunk (for the post-end_call hang-up)
        self._partial_sent = {"customer": False, "agent": False}

    # ------------------------------------------------------------------ tools → UI
    async def _on_tool(self, name: str, args: dict[str, Any], out: dict[str, Any]) -> None:
        if name == "record_belief" and str(args.get("slot", "")).startswith("understood"):
            await self.set_state("TEACH_BACK")
        elif name in STATE_BY_TOOL and not (name == "get_policy_facts" and self.state in ("TEACH_BACK", "CLOSE")):
            await self.set_state(STATE_BY_TOOL[name])
        if name == "end_call" and out.get("ok"):
            self.end_requested.set()
        await self.send_json({"type": "tool", "name": name, "args": args, "result": out})

    # ------------------------------------------------------------------ session
    async def open_session(self):
        """Returns (live_request_queue, async iterator of ADK events)."""
        from google.adk.agents import LiveRequestQueue
        from google.adk.runners import InMemoryRunner
        from google.genai import types

        _patch_adk_audio()
        agent = build_agent(self.call, self._on_tool, self.model)
        runner = InMemoryRunner(agent=agent, app_name=APP)
        session = await runner.session_service.create_session(app_name=APP, user_id="customer")
        lrq = LiveRequestQueue()
        lrq.send_content(types.Content(role="user", parts=[types.Part(text=KICKOFF)]))
        events = runner.run_live(user_id="customer", session_id=session.id, live_request_queue=lrq,
                                 run_config=run_config(self.silence_ms))
        return lrq, events

    async def run(self, inbox: asyncio.Queue) -> dict[str, Any]:
        if not settings.auth_mode():
            raise RuntimeError("adk_live needs GEMINI_API_KEY or Vertex AI (GOOGLE_GENAI_USE_VERTEXAI) in .env")
        self.model = settings.live_model()
        self.engine = os.environ.get("VOICE_ENGINE", "direct")
        await self.send_json({"type": "model", "model": self.model, "auth": settings.auth_mode(), "engine": self.engine})
        if self.engine == "adk":
            lrq, events = await self.open_session()
            return await self.drive(inbox, lrq, events)
        # Google sometimes refuses a Live session for a moment (quota "Resource exhausted", handshake timeout, 503).
        # If that happens before the agent has said or done anything, quietly try again instead of failing the call.
        for attempt in range(3):
            direct = DirectLive(self)
            try:
                return await self.drive(inbox, direct, direct.events())
            except Exception as e:  # noqa: BLE001
                if attempt < 2 and is_transient(e) and not self.started and not self.hung_up.is_set():
                    log.warning("live session refused (%s); retry %d", str(e)[:120], attempt + 1)
                    await self.send_json({"type": "notice", "text": "Connecting… one moment."})
                    await asyncio.sleep(2 + 3 * attempt)
                    continue
                raise

    async def drive(self, inbox: asyncio.Queue, lrq: Any, events: AsyncIterator[Any]) -> dict[str, Any]:
        from google.genai import types

        await self.set_state("DISCLOSURE")

        async def sender() -> None:
            while True:
                item = await inbox.get()
                if item is None or (isinstance(item, dict) and item.get("type") == "hangup"):
                    self.hung_up.set()
                    return
                if isinstance(item, (bytes, bytearray)):
                    vad_events = self.timer.feed(bytes(item))
                    lrq.send_realtime(types.Blob(data=bytes(item), mime_type="audio/pcm;rate=16000"))
                    # Gemini's own end-of-speech detection did not close the customer's turn in testing, so the
                    # agent never answered. Our VAD uses the same senior-pacing silence window; when it hears the
                    # customer stop, flush the turn (Live API audio_stream_end; audio resumes with the next frame).
                    if "end" in vad_events:
                        import time

                        self.turn_end_t = time.perf_counter()
                    if "end" in vad_events and os.environ.get("VOICE_LOCAL_TURN_END", "1") == "1":
                        lrq.send_audio_stream_end()

        async def receiver() -> None:
            async for ev in events:
                if await self.handle(ev):
                    return

        async def goodbye() -> None:
            """After end_call succeeded, hang up once the agent has been quiet for a moment (some models send no
            further turn_complete after the last tool response)."""
            import time

            await self.end_requested.wait()
            while time.perf_counter() - self.last_audio_t < float(os.environ.get("VOICE_HANGUP_AFTER_S", "3")):
                await asyncio.sleep(0.25)

        async def watchdog() -> None:
            """The customer finished speaking but the agent has not answered: say so on screen, then nudge it."""
            import time

            nudges = 0
            while True:
                await asyncio.sleep(1)
                te = self.turn_end_t
                if not te or self.last_audio_t >= te or self.end_requested.is_set():
                    nudges = 0 if (not te or self.last_audio_t >= te) else nudges
                    continue
                waited = time.perf_counter() - te
                if nudges == 0 and waited > 4:
                    nudges = 1
                    await self.send_json({"type": "notice", "text": "Still thinking… please wait a moment."})
                elif nudges == 1 and waited > 5.5:
                    nudges = 2
                    log.warning("live: no reply %.0fs after the customer finished; nudging", waited)
                    if hasattr(lrq, "nudge"):
                        lrq.nudge()
                elif nudges == 2 and waited > 11:
                    nudges = 3
                    log.warning("live: still no reply %.0fs after the customer finished; nudging again", waited)
                    if hasattr(lrq, "nudge"):
                        lrq.nudge()

        tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
        stop = asyncio.create_task(self.hung_up.wait())
        bye = asyncio.create_task(goodbye())
        tasks.append(asyncio.create_task(watchdog()))
        try:
            done, _ = await asyncio.wait([tasks[1], stop, bye], timeout=float(os.environ.get("MAX_CALL_S", "420")),
                                         return_when=asyncio.FIRST_COMPLETED)
        finally:
            lrq.close()
            for t in [*tasks, stop, bye]:
                t.cancel()
            aclose = getattr(events, "aclose", None)
            if aclose:
                try:
                    await asyncio.wait_for(aclose(), timeout=3)
                except Exception:  # noqa: BLE001
                    pass
        if tasks[1] in done and tasks[1].exception():
            raise tasks[1].exception()
        return await self.wrap_up(timed_out=not done)

    async def handle(self, ev: Any) -> bool:
        """One ADK event → protocol messages. Returns True when the call is over."""
        u = getattr(ev, "usage_metadata", None)
        if u:
            self.tokens_in += u.prompt_token_count or 0
            self.tokens_out += (u.candidates_token_count or 0) + (getattr(u, "thoughts_token_count", 0) or 0)
            await self.send_json({"type": "usage", "tokens_in": self.tokens_in, "tokens_out": self.tokens_out})
        if getattr(ev, "interrupted", None):
            self.interruptions += 1
            await self.send_json({"type": "interrupted"})
        for role, tr in (("customer", getattr(ev, "input_transcription", None)),
                         ("agent", getattr(ev, "output_transcription", None))):
            if tr and (tr.text or tr.finished):
                await self._caption(role, tr.text or "", bool(tr.finished))
        content = getattr(ev, "content", None)
        for p in (content.parts if content and content.parts else []):
            if p.inline_data and p.inline_data.data and (p.inline_data.mime_type or "").startswith("audio"):
                ms = self.timer.on_agent_audio()
                if ms is not None:
                    await self.send_json({"type": "turn", "latency_ms": ms})
                await self.send_audio(p.inline_data.data)
                import time

                self.last_audio_t = time.perf_counter()
                self.started = True
        if getattr(ev, "turn_complete", None) and self.end_requested.is_set():
            return True
        return False

    async def _caption(self, role: str, text: str, finished: bool) -> None:
        if not finished:
            self._partial_sent[role] = True
            await self.send_json({"type": "transcript", "role": role, "text": text, "final": False})
            return
        if text.strip():
            self.transcript.append({"role": role, "text": text.strip()})
        show = text if (role == "customer" or not self._partial_sent[role]) else ""
        self._partial_sent[role] = False
        await self.send_json({"type": "transcript", "role": role, "text": show, "final": True})

    async def wrap_up(self, timed_out: bool = False) -> dict[str, Any]:
        spoke = any(t["role"] == "customer" for t in self.transcript)
        reached = spoke or bool(self.call.beliefs) or bool(self.timer.latencies)
        check = await post_call.run(self.call, self.transcript) if reached else None
        res = self.finish(reached=reached, model=self.model, auth=settings.auth_mode(),
                          interruptions=self.interruptions, transcript=self.transcript,
                          engine=getattr(self, "engine", "adk"))
        if getattr(self, "engine", "adk") == "direct":
            res["backend"] = "consentiq_voice_direct"  # honest label: Gemini Live via google-genai, not ADK run_live
        res["ended"] = self.call.ended or ("hung_up" if self.hung_up.is_set() else
                                           "timeout" if timed_out else "session_closed")
        if check:
            res["post_call_check"] = {k: check[k] for k in check if k not in ("beliefs",)}
            res["tokens_in"] += check.get("tokens_in", 0)
            res["tokens_out"] += check.get("tokens_out", 0)
        return res


# ------------------------------------------------------------------------------------------------ direct engine
def _ns(**kw: Any) -> Any:
    from types import SimpleNamespace

    base = dict(usage_metadata=None, interrupted=None, input_transcription=None, output_transcription=None,
                content=None, turn_complete=None)
    return SimpleNamespace(**{**base, **kw})


_TRANSIENT = ("exhaust", "1011", "1008", "1006", "1013", "429", "503", "unavailable", "timed out", "timeout",
              "handshake", "keepalive", "overloaded", "try again later")


def is_transient(e: BaseException) -> bool:
    t = f"{type(e).__name__} {e}".lower()
    return any(k in t for k in _TRANSIENT)


class DirectLive:
    """Default voice engine (VOICE_ENGINE=direct): one Gemini Live session through google-genai, shaped like ADK's
    LiveRequestQueue + event stream so AdkLiveBackend.drive/handle stay the same.

    Why not ADK run_live for the call itself: with google-adk 2.15.1 a live tool call ran twice (two function
    responses for one call id) and real sessions then hung or were closed by the server at the first tool call.
    Here our code runs each tool exactly once and answers with send_tool_response. Same agent script, tools,
    rules and post-call check (app/voice/agent.py, app/tools); ADK still runs the planner (WP3).
    """

    def __init__(self, backend: AdkLiveBackend) -> None:
        import collections

        from app.ui.vad import EnergyVAD

        self.b = backend
        self.out: asyncio.Queue = asyncio.Queue()
        self.seen_calls: set[str] = set()
        self.buf = {"customer": "", "agent": ""}
        # VOICE_TURNS=local (default): OUR VAD decides when the customer starts/stops (same senior-pacing silence
        # window) and tells Gemini with activity_start / activity_end. Gemini's automatic end-of-speech detection
        # took 10-20 s or never closed the turn in testing. Only speech is streamed, which also cuts input tokens.
        self.local_turns = os.environ.get("VOICE_TURNS", "local") == "local"
        self.vad = self._new_vad()
        self.pre: collections.deque = collections.deque(maxlen=25)  # ~0.5 s of audio before speech is detected
        self.active = False
        self.awaiting = False  # the customer finished a turn and the agent has not produced output yet
        self.out_since_end = True
        self.reprompts = 0
        self.cust_text = ""
        self.idle_frames = 0  # keep-alive: Gemini closes a session that receives nothing ("client inactivity")

    # --- LiveRequestQueue-like (sync, called from drive's sender) ---
    def send_realtime(self, blob: Any) -> None:
        if not self.local_turns:
            self.out.put_nowait(("audio", blob))
            return
        ev = self.vad.feed(blob.data)
        if not self.active:
            self.pre.append(blob)
            self.idle_frames += 1
            if self.idle_frames % 100 == 0:  # ~every 2 s of quiet: one short silent frame outside any activity
                from google.genai import types

                self.out.put_nowait(("audio", types.Blob(data=b"\0" * 640, mime_type="audio/pcm;rate=16000")))
            if "start" in ev:
                self.active = True
                self.cust_text = ""
                self.active_since = None
                self.out.put_nowait(("start", None))
                for b in self.pre:
                    self.out.put_nowait(("audio", b))
                self.pre.clear()
            return
        self.out.put_nowait(("audio", blob))
        if "end" in ev:
            self.active = False
            self._mark_end()
            self.out.put_nowait(("stop", None))
            return
        import time

        now = time.perf_counter()
        self.active_since = getattr(self, "active_since", None) or now
        if now - self.active_since > float(os.environ.get("VOICE_MAX_TURN_S", "20")):
            self._force_stop("turn longer than the cap")

    def send_audio_stream_end(self) -> None:
        if not self.local_turns:
            self.out.put_nowait(("end", None))
            return
        # drive()'s VAD heard the customer stop. Our own VAD inside this class can disagree (room noise keeps it "active"),
        # and then Gemini never gets activity_end and never answers. Close the activity here whenever drive() says so.
        self._force_stop("drive VAD")

    def _new_vad(self):
        """Interrupting the agent needs real, sustained speech: a breath, room noise or a little echo above a very low
        level used to register as 'customer started talking', which cut the agent off (the voice then never came)."""
        from app.ui.vad import EnergyVAD

        return EnergyVAD(silence_ms=self.b.silence_ms, threshold_dbfs=float(os.environ.get("VOICE_VAD_DBFS", "-40")),
                         min_speech_ms=int(os.environ.get("VOICE_MIN_SPEECH_MS", "300")), warmup_ms=500)

    def _mark_end(self) -> None:
        self.awaiting, self.out_since_end, self.reprompts = True, False, 0

    def _force_stop(self, why: str) -> None:
        if self.active:
            log.info("live: forcing activity_end (%s)", why)
            self.active = False
            self._mark_end()
            self.vad = self._new_vad()
            self.out.put_nowait(("stop", None))

    def nudge(self, text: str | None = None) -> None:
        self._force_stop("nudge")  # an open activity would swallow the nudge
        self.out.put_nowait(("nudge", text))

    def close(self) -> None:
        self.out.put_nowait(("close", None))

    def config(self):
        from google.genai import types

        from app.ui.standin_agent import gemini_tool_declarations

        from .agent import instruction

        rc = run_config(self.b.silence_ms)
        ric = rc.realtime_input_config
        if self.local_turns:
            ric = types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(disabled=True),
                activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS)  # barge-in still works
        return types.LiveConnectConfig(
            response_modalities=["AUDIO"], system_instruction=instruction(self.b.call),
            tools=gemini_tool_declarations(), speech_config=rc.speech_config,
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            realtime_input_config=ric,
            context_window_compression=rc.context_window_compression)

    async def _pump(self, session: Any) -> None:
        from google.genai import types

        while True:
            kind, item = await self.out.get()
            if kind == "close":
                return
            if kind == "audio":
                await session.send_realtime_input(audio=item)
            elif kind == "start":
                log.info("live: customer activity_start")
                await session.send_realtime_input(activity_start=types.ActivityStart())
            elif kind == "stop":
                log.info("live: customer activity_end")
                await session.send_realtime_input(activity_end=types.ActivityEnd())
            elif kind == "end":
                await session.send_realtime_input(audio_stream_end=True)
            elif kind == "nudge":  # the customer is waiting for an answer: ask the agent to reply now
                text = item or "(The customer finished speaking and is waiting. Please reply now, in one or two short sentences.)"
                if self.b.model.startswith("gemini-3"):
                    await session.send_realtime_input(text=text)
                else:
                    await session.send_client_content(
                        turns=types.Content(role="user", parts=[types.Part(text=text)]), turn_complete=True)

    def _flush(self, role: str) -> list[Any]:
        text, self.buf[role] = self.buf[role], ""
        if not text.strip():
            return []
        tr = _ns().__class__(text=text, finished=True)
        return [_ns(input_transcription=tr) if role == "customer" else _ns(output_transcription=tr)]

    async def _tools(self, session: Any, tool_call: Any) -> None:
        from google.genai import types

        responses = []
        for fc in tool_call.function_calls or []:
            if fc.id in self.seen_calls:
                continue
            self.seen_calls.add(fc.id)
            args = dict(fc.args or {})
            out = self.b.call.call_tool(fc.name, args)
            self.b.started = True
            await self.b._on_tool(fc.name, args, out)
            responses.append(types.FunctionResponse(id=fc.id, name=fc.name, response=out))
        if responses:
            await session.send_tool_response(function_responses=responses)

    async def events(self):
        from google.genai import types

        T = _ns().__class__
        client = settings.client()
        async with client.aio.live.connect(model=self.b.model, config=self.config()) as session:
            pump = asyncio.create_task(self._pump(session))
            try:
                from .agent import KICKOFF

                if self.b.model.startswith("gemini-3"):  # 3.x Live takes text as realtime input
                    await session.send_realtime_input(text=KICKOFF)
                else:
                    await session.send_client_content(
                        turns=types.Content(role="user", parts=[types.Part(text=KICKOFF)]), turn_complete=True)
                while True:
                    async for msg in session.receive():
                        u = msg.usage_metadata
                        if u:
                            yield _ns(usage_metadata=T(prompt_token_count=u.prompt_token_count or 0,
                                                       candidates_token_count=u.response_token_count or 0,
                                                       thoughts_token_count=getattr(u, "thoughts_token_count", 0) or 0))
                        if getattr(msg, "go_away", None):
                            log.warning("live: go_away %s", msg.go_away)
                        if msg.tool_call:
                            self.out_since_end = True
                            log.info("live: tool_call %s", [f.name for f in (msg.tool_call.function_calls or [])])
                            for e in self._flush("customer"):
                                yield e
                            await self._tools(session, msg.tool_call)
                            log.info("live: tool_response sent")
                        sc = msg.server_content
                        if not sc:
                            continue
                        if sc.model_turn and sc.model_turn.parts:
                            self.out_since_end, self.awaiting = True, False
                        if sc.turn_complete:
                            log.info("live: turn_complete")
                            if self.awaiting and not self.out_since_end and self.reprompts < 2 \
                                    and not self.b.end_requested.is_set():
                                # Gemini ended its turn without saying or doing anything: ask again, with the words in text
                                self.reprompts += 1
                                said = (self.cust_text or "").strip()
                                log.warning("live: EMPTY turn after the customer finished; re-asking (%d) with text %r",
                                            self.reprompts, said[:80])
                                self.nudge(
                                    f'(The customer just said: "{said}". Continue the call now: reply in one or two short '
                                    f"sentences and follow your steps; call record_belief if they told you what they believe.)"
                                    if said else None)
                        if sc.interrupted:
                            log.info("live: interrupted")
                            for e in self._flush("agent"):
                                yield e
                            yield _ns(interrupted=True)
                        if sc.model_turn and not getattr(self, "_logged_audio", False):
                            log.info("live: first agent audio of turn")
                            self._logged_audio = True
                        if sc.turn_complete:
                            self._logged_audio = False
                        if sc.input_transcription and sc.input_transcription.text:
                            self.buf["customer"] += sc.input_transcription.text
                            self.cust_text += sc.input_transcription.text
                            yield _ns(input_transcription=T(text=sc.input_transcription.text, finished=False))
                        if sc.output_transcription and sc.output_transcription.text:
                            for e in self._flush("customer"):  # agent started answering: customer turn is over
                                yield e
                            self.buf["agent"] += sc.output_transcription.text
                            yield _ns(output_transcription=T(text=sc.output_transcription.text, finished=False))
                        if sc.model_turn and sc.model_turn.parts:
                            yield _ns(content=sc.model_turn)
                        if sc.turn_complete:
                            for role in ("customer", "agent"):
                                for e in self._flush(role):
                                    yield e
                            yield _ns(turn_complete=True)
            finally:
                pump.cancel()
