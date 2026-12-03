"""Call backends behind the /ws/call bridge (see PROTOCOL.md).

* MockBackend        – offline, no API key. Scripted agent lines voiced as synthetic tone bursts (NOT speech),
                       real turn taking + barge-in on the customer's audio, outcome from app/voice_mock/mock_calls.json.
                       Exercises the whole audio path; every number it produces is marked mock.
* GeminiLiveBackend  – STAND-IN voice agent: one Gemini Live native-audio session with the stand-in tools/rules in
                       standin_agent.py. Kept for comparison runs.
* AdkLiveBackend     – WP1 voice agent: ADK run_live + Gemini Live (app/voice/backend.py), key or Vertex AI.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import math
import os
import time
from typing import Any, Awaitable, Callable

import numpy as np

from .standin_agent import PRODUCT_FACTS, CallState, gemini_tool_declarations, system_prompt
from .vad import EnergyVAD

SendJson = Callable[[dict[str, Any]], Awaitable[None]]
SendAudio = Callable[[bytes], Awaitable[None]]
OUT_RATE = 24000
OUT_CHUNK_MS = 40


class TurnTimer:
    """Server-side latency: last loud customer frame -> first agent audio of the reply."""

    def __init__(self, silence_ms: int) -> None:
        self.vad = EnergyVAD(silence_ms=silence_ms)
        self.awaiting_reply = False
        self.latencies: list[int] = []

    def feed(self, pcm: bytes) -> list[str]:
        ev = self.vad.feed(pcm)
        if "start" in ev:
            self.awaiting_reply = True
        return ev

    def on_agent_audio(self) -> int | None:
        if self.awaiting_reply and self.vad.last_voiced_t is not None:
            self.awaiting_reply = False
            ms = round((time.perf_counter() - self.vad.last_voiced_t) * 1000)
            self.latencies.append(ms)
            return ms
        return None


class Backend:
    name = "base"
    mock = True
    model = None

    def __init__(self, call: CallState, send_json: SendJson, send_audio: SendAudio, silence_ms: int = 1200) -> None:
        self.call, self.send_json, self.send_audio = call, send_json, send_audio
        self.silence_ms = silence_ms
        self.timer = TurnTimer(silence_ms)
        self.tokens_in = self.tokens_out = 0
        self.t0 = time.perf_counter()
        self.state = None

    async def set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            await self.send_json({"type": "state", "state": state})

    async def run(self, inbox: asyncio.Queue) -> dict[str, Any]:  # pragma: no cover - interface
        raise NotImplementedError

    def finish(self, reached: bool = True, **extra: Any) -> dict[str, Any]:
        res = self.call.result(latency_ms=self.timer.latencies, tokens_in=self.tokens_in, tokens_out=self.tokens_out,
                               backend=self.name, mock=self.mock, duration_s=time.perf_counter() - self.t0,
                               reached=reached)
        res.update(extra)
        return res


# ------------------------------------------------------------------------------------------------ mock
def tone_speech(text: str, rate: int = OUT_RATE) -> bytes:
    """Synthetic 'voice': syllable-like tone bursts whose length follows the text. Not speech – a test signal."""
    syllables = max(3, len(text) // 3)
    out = []
    rng = np.random.default_rng(len(text))
    for i in range(syllables):
        dur = 0.11 + 0.05 * rng.random()
        t = np.arange(int(rate * dur)) / rate
        f0 = 170 + 40 * math.sin(i / 2.0)
        env = np.sin(np.pi * t / dur) ** 2
        wave = (np.sin(2 * np.pi * f0 * t) + 0.4 * np.sin(2 * np.pi * 2 * f0 * t)) * env * 0.25
        out.append(wave)
        if i % 5 == 4:
            out.append(np.zeros(int(rate * 0.18)))
    x = np.concatenate(out)
    return (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()


MOCK_LINES = {
    "hinglish": {
        "DISCLOSURE": "Namaste {first} ji, main aapke bank ki taraf se ek AI assistant bol rahi hoon. Aapne {month} mein "
                      "{product} liya tha, uske baare mein do minute baat kar sakte hain? Call quality ke liye record ho rahi hai.",
        "IDENTITY": "Pehle confirm kar loon, aapka naam, aur aapne kaunsa product kis mahine liya tha?",
        "DISCOVERY": "Dhanyavaad. Aapko is product ke baare mein kya bataya gaya tha?",
        "CORRECTION": "Ek baat saaf kar doon: {returns} {lockin}",
        "TEACH_BACK_1": "Ab aap apne shabdon mein bataiye, returns guaranteed hain ya market ke hisaab se?",
        "TEACH_BACK_2": "Aur paisa kitne saal ke liye lock hai?",
        "TEACH_BACK_3": "Aur ismein kaun se charges lagte hain?",
        "CLOSE": "Bahut dhanyavaad {first} ji. {officer}{freelook}",
        "officer": "Bank ke ek officer aapko call karenge. ",
        "freelook": "Aapke paas abhi {days} free-look din bache hain.",
    },
    "english": {
        "DISCLOSURE": "Hello {first} ji, I am an AI assistant calling from your bank about the {product} you bought in "
                      "{month}. Do you have two minutes? This call is recorded for quality.",
        "IDENTITY": "First, may I confirm your name, and which product you bought and in which month?",
        "DISCOVERY": "Thank you. What were you told about this product?",
        "CORRECTION": "Let me make one thing clear: {returns} {lockin}",
        "TEACH_BACK_1": "Could you tell me in your own words: are the returns guaranteed or market-linked?",
        "TEACH_BACK_2": "And for how many years is the money locked in?",
        "TEACH_BACK_3": "And which charges apply?",
        "CLOSE": "Thank you very much {first} ji. {officer}{freelook}",
        "officer": "An officer from the bank will call you. ",
        "freelook": "You have {days} free-look days left.",
    },
}
MOCK_LINES["hindi"] = MOCK_LINES["hinglish"]
MOCK_FLOW = ["DISCLOSURE", "IDENTITY", "DISCOVERY", "CORRECTION", "TEACH_BACK_1", "TEACH_BACK_2", "TEACH_BACK_3", "CLOSE"]


class MockBackend(Backend):
    name = "mock"
    mock = True

    def __init__(self, *a: Any, **kw: Any) -> None:
        super().__init__(*a, **kw)
        from app.voice_mock.server import fake_call  # scripted outcomes shared with the A2A mock

        self.scripted = fake_call(self.call.policy_id)
        self.lines = MOCK_LINES.get(self.call.sale.get("language", "english"), MOCK_LINES["english"])
        self.customer_turns = 0

    def _text(self, key: str) -> str:
        s = self.call.sale
        f = PRODUCT_FACTS[s["product_type"]]
        fl = self.call.free_look_status()
        flagged = self.scripted["outcome"] in ("POSSIBLE_DISPUTE", "HUMAN_REVIEW", "CONFUSED")
        return self.lines[key].format(
            first=s["customer_name"].split()[0], product=s["product_name"],
            month=dt.date.fromisoformat(s["sale_date"]).strftime("%B"), returns=f["returns"], lockin=f["lockin"],
            officer=self.lines["officer"] if flagged else "",
            freelook=self.lines["freelook"].format(days=fl["days_left"]) if fl["applies"] else "")

    async def _speak(self, text: str, inbox_events: asyncio.Queue) -> bool:
        """Stream one agent line in real time. Returns False if the customer barged in."""
        await self.send_json({"type": "transcript", "role": "agent", "text": text, "final": True})
        pcm = tone_speech(text)
        step = OUT_RATE * 2 * OUT_CHUNK_MS // 1000
        first = True
        for i in range(0, len(pcm), step):
            if first:
                ms = self.timer.on_agent_audio()
                if ms is not None:
                    await self.send_json({"type": "turn", "latency_ms": ms})
                first = False
            await self.send_audio(pcm[i:i + step])
            await asyncio.sleep(OUT_CHUNK_MS / 1000 * 0.95)
            if self._drain(inbox_events) == "barge_in":
                await self.send_json({"type": "interrupted"})
                return False
            if self.hung_up:
                return False
        return True

    def _drain(self, q: asyncio.Queue) -> str | None:
        hit = None
        while not q.empty():
            ev = q.get_nowait()
            if ev == "start":
                hit = "barge_in"
            elif ev == "hangup":
                self.hung_up = True
        return hit

    async def _wait_customer(self, q: asyncio.Queue, timeout: float = 25.0) -> bool:
        """Wait for one customer utterance (VAD start -> end). False on hangup / silence timeout."""
        started = self.timer.vad.in_speech
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline and not self.hung_up:
            try:
                ev = await asyncio.wait_for(q.get(), timeout=0.1)
            except asyncio.TimeoutError:
                continue
            if ev == "hangup":
                self.hung_up = True
                return False
            if ev == "start":
                started = True
            if ev == "end" and started:
                spoken = (self.timer.vad.last_voiced_t or 0) - (self.timer.vad.speech_started_t or 0)
                self.customer_turns += 1
                await self.send_json({"type": "transcript", "role": "customer", "final": True,
                                      "text": f"(customer spoke ~{max(spoken, 0.2):.1f} s; mock has no speech recognition)"})
                return True
        return False

    async def run(self, inbox: asyncio.Queue) -> dict[str, Any]:
        self.hung_up = False
        events: asyncio.Queue = asyncio.Queue()

        async def pump() -> None:
            while True:
                item = await inbox.get()
                if item is None or (isinstance(item, dict) and item.get("type") == "hangup"):
                    await events.put("hangup")
                    return
                if isinstance(item, (bytes, bytearray)):
                    for ev in self.timer.feed(bytes(item)):
                        await events.put(ev)

        pump_task = asyncio.create_task(pump())
        reached = True
        try:
            for key in MOCK_FLOW:
                if key == "CORRECTION" and self.scripted["outcome"] == "CONFIRMED":
                    continue
                await self.set_state("TEACH_BACK" if key.startswith("TEACH_BACK") else key)
                # If the customer barges in, the line stops and their interruption counts as the answer
                # (a real agent responds to what was said; repeating the line can loop with a talkative customer).
                await self._speak(self._text(key), events)
                if self.hung_up or key == "CLOSE":
                    break
                if not await self._wait_customer(events):
                    reached = self.customer_turns > 0
                    break
        finally:
            pump_task.cancel()
        reached = reached and self.customer_turns > 0  # hung up / silent before saying anything -> UNREACHED
        # Beliefs / quotes / rules come from the scripted mock outcome (mock_calls.json), not from this audio.
        for b in self.scripted.get("beliefs", []):
            self.call.beliefs.append(b)
        self.call.quotes.extend(self.scripted.get("quotes", []))
        res = self.finish(reached=reached)
        res.update(outcome=self.scripted["outcome"] if reached else "UNREACHED",
                   rule_ids=self.scripted.get("rule_ids", []))
        if self.scripted.get("post_call_check") and reached:
            res["post_call_check"] = self.scripted["post_call_check"]
        res["customer_turns"] = self.customer_turns
        return res


# ------------------------------------------------------------------------------------------------ Gemini Live
_MODEL_CACHE: dict[str, str] = {}

STATE_BY_TOOL = {"verify_soft": "IDENTITY", "record_belief": "DISCOVERY", "get_policy_facts": "CORRECTION",
                 "book_callback": "CLOSE", "free_look_status": "CLOSE", "end_call": "CLOSE"}


def api_key() -> str | None:
    from app.planner import config  # noqa: F401  (loads .env / prototype/.env)

    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")


def live_model(client) -> str:
    if os.environ.get("LIVE_MODEL"):
        return os.environ["LIVE_MODEL"]
    if "m" not in _MODEL_CACHE:
        live = [m.name.replace("models/", "") for m in client.models.list()
                if "bidiGenerateContent" in (getattr(m, "supported_actions", None) or [])]
        pick = next((n for pref in ("native-audio", "live") for n in live if pref in n), None)
        if not pick:
            raise RuntimeError("No Gemini Live model found for this key – set LIVE_MODEL")
        _MODEL_CACHE["m"] = pick
    return _MODEL_CACHE["m"]


class GeminiLiveBackend(Backend):
    name = "gemini_live_standin"
    mock = False

    async def run(self, inbox: asyncio.Queue) -> dict[str, Any]:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key())
        self.model = live_model(client)
        voice = os.environ.get("LIVE_VOICE", "Kore")
        cfg = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=system_prompt(self.call),
            tools=gemini_tool_declarations(),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))),
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    silence_duration_ms=self.silence_ms,
                    end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW)),
        )
        await self.send_json({"type": "model", "model": self.model})
        hung_up = asyncio.Event()
        end_requested = asyncio.Event()
        cust_buf: list[str] = []

        async with client.aio.live.connect(model=self.model, config=cfg) as s:
            await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(
                text="(The call has connected. Start with step 1, DISCLOSURE.)")]), turn_complete=True)
            await self.set_state("DISCLOSURE")

            async def sender() -> None:
                while True:
                    item = await inbox.get()
                    if item is None or (isinstance(item, dict) and item.get("type") == "hangup"):
                        hung_up.set()
                        return
                    if isinstance(item, (bytes, bytearray)):
                        self.timer.feed(bytes(item))
                        await s.send_realtime_input(audio=types.Blob(data=bytes(item),
                                                                     mime_type="audio/pcm;rate=16000"))

            async def receiver() -> None:
                while True:
                    async for msg in s.receive():
                        if msg.usage_metadata:
                            u = msg.usage_metadata  # per-response counts; summed over the call
                            self.tokens_in += u.prompt_token_count or 0
                            self.tokens_out += u.response_token_count or 0
                            await self.send_json({"type": "usage", "tokens_in": self.tokens_in,
                                                  "tokens_out": self.tokens_out})
                        if msg.tool_call:
                            resps = []
                            for fc in msg.tool_call.function_calls:
                                args = dict(fc.args or {})
                                out = self.call.call_tool(fc.name, args)
                                if fc.name == "record_belief" and str(args.get("slot", "")).startswith("understood"):
                                    await self.set_state("TEACH_BACK")
                                elif fc.name in STATE_BY_TOOL:
                                    await self.set_state(STATE_BY_TOOL[fc.name])
                                if fc.name == "end_call":
                                    end_requested.set()
                                await self.send_json({"type": "tool", "name": fc.name, "args": args, "result": out})
                                resps.append(types.FunctionResponse(id=fc.id, name=fc.name, response=out))
                            await s.send_tool_response(function_responses=resps)
                        sc = msg.server_content
                        if not sc:
                            continue
                        if sc.interrupted:
                            await self.send_json({"type": "interrupted"})
                        if sc.input_transcription and sc.input_transcription.text:
                            cust_buf.append(sc.input_transcription.text)
                            await self.send_json({"type": "transcript", "role": "customer",
                                                  "text": sc.input_transcription.text, "final": False})
                        if sc.output_transcription and sc.output_transcription.text:
                            await self.send_json({"type": "transcript", "role": "agent",
                                                  "text": sc.output_transcription.text, "final": False})
                        if sc.model_turn:
                            for p in sc.model_turn.parts or []:
                                if p.inline_data and p.inline_data.data:
                                    ms = self.timer.on_agent_audio()
                                    if ms is not None:
                                        await self.send_json({"type": "turn", "latency_ms": ms})
                                    await self.send_audio(p.inline_data.data)
                        if sc.turn_complete:
                            if cust_buf:
                                await self.send_json({"type": "transcript", "role": "customer",
                                                      "text": "".join(cust_buf).strip(), "final": True})
                                cust_buf.clear()
                            await self.send_json({"type": "transcript", "role": "agent", "text": "", "final": True})
                            if end_requested.is_set():
                                return

            tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
            stop = asyncio.create_task(hung_up.wait())
            max_s = float(os.environ.get("MAX_CALL_S", "420"))
            done, _ = await asyncio.wait([tasks[1], stop], timeout=max_s, return_when=asyncio.FIRST_COMPLETED)
            for t in [*tasks, stop]:
                t.cancel()
            for t in done:
                if t is tasks[1] and t.exception():
                    raise t.exception()
        reached = bool(self.timer.latencies) or bool(self.call.beliefs)
        res = self.finish(reached=reached, model=self.model)
        res["ended"] = self.call.ended or ("hung_up" if hung_up.is_set() else "timeout")
        return res


BACKENDS = {"mock": MockBackend, "gemini_live": GeminiLiveBackend}



def _adk_live(*a: Any, **kw: Any) -> Backend:
    """WP1 – the real voice agent (ADK run_live). Lazy: app.voice.backend subclasses Backend above."""
    from app.voice.backend import AdkLiveBackend

    return AdkLiveBackend(*a, **kw)


BACKENDS["adk_live"] = _adk_live


def available_backends() -> dict[str, bool]:
    from app.voice import settings as voice_settings

    return {"mock": True, "gemini_live": bool(api_key()), "adk_live": bool(voice_settings.auth_mode())}
