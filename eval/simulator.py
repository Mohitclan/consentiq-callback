"""Call simulator: senior personas phone the voice agent through the same /ws/call bridge the browser uses.

    python eval/simulator.py                                   # mock agent, 8 personas x 3 conditions = 24 calls
    python eval/simulator.py --backend gemini_live             # stand-in Gemini Live agent (needs GEMINI_API_KEY)
    python eval/simulator.py --backend adk_live                # WP1 ADK run_live agent (key or Vertex AI)
    python eval/simulator.py --persona-mode live --backend gemini_live   # persona voiced by a 2nd Gemini Live session
    python eval/simulator.py --bridge ws://127.0.0.1:8080/ws/call        # use an already running bridge (e.g. WP1)

Persona modes
  clips  – each persona speaks its scripted TTS lines (eval/audio/personas), one per customer turn, with noise mixed
           in at the condition's SNR. Interrupts on cue (barge_in_after_ms). Deterministic; no persona API calls.
  live   – v1 "second Gemini voice": a Gemini Live session plays the persona from its prompt (personas.json).

Conditions: clean, traffic10, traffic5, kitchen10, kitchen5 (noise kind + SNR dB). Default: clean,traffic10,kitchen5.
Latency here = last voiced sample of the persona's (clean) line -> first agent audio frame received afterwards.
Every result records the backend; mock results are marked mock and must never be quoted as measured.
Writes eval/results/<run_id>/calls.jsonl (+ one JSON per call) and the eval report (eval/report.py).
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import time
import zlib
from typing import Any

import numpy as np
import websockets

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
import noise  # noqa: E402

FRAME_MS = 20
FRAME_BYTES = 16000 * 2 * FRAME_MS // 1000
AGENT_RATE = 24000
COND_RE = re.compile(r"^(clean|traffic|kitchen)(\d+)?$")


def parse_condition(c: str) -> tuple[str, str | None, float | None]:
    m = COND_RE.match(c)
    if not m or (m.group(1) != "clean" and not m.group(2)):
        raise SystemExit(f"bad condition {c!r}; use clean, traffic10, kitchen5, ...")
    return c, (None if m.group(1) == "clean" else m.group(1)), (float(m.group(2)) if m.group(2) else None)


def load_personas() -> dict[str, Any]:
    return json.loads((HERE / "personas.json").read_text(encoding="utf-8"))


def clip(persona_id: str, i: int) -> np.ndarray:
    return noise.read_wav(HERE / "audio" / "personas" / persona_id / f"{i:02d}.wav")


def filler(lang: str, i: int) -> np.ndarray:
    return noise.read_wav(HERE / "audio" / "personas" / "fillers" / f"{lang}_{i:02d}.wav")


def resample(pcm: bytes, src: int, dst: int) -> np.ndarray:
    x = np.frombuffer(pcm[: len(pcm) - len(pcm) % 2], dtype="<i2").astype(np.float32)
    if src == dst or not len(x):
        return x
    n = int(len(x) * dst / src)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


class AgentPlayback:
    """Models the customer's speaker: agent audio plays in real time, flushed on `interrupted`."""

    def __init__(self) -> None:
        self.play_end = 0.0
        self.turn_start: float | None = None
        self.spoke_since_customer = False
        self.first_audio_after: list[float] = []

    def on_audio(self, nbytes: int, now: float) -> None:
        dur = nbytes / 2 / AGENT_RATE
        if now >= self.play_end:  # silence before this chunk -> a new agent turn starts
            self.turn_start = now
        self.play_end = max(self.play_end, now) + dur
        self.spoke_since_customer = True

    def speaking(self, now: float) -> bool:
        return now < self.play_end

    def flush(self, now: float) -> None:
        self.play_end = now


class CallRun:
    def __init__(self, persona: dict[str, Any], fillers: dict[str, list], condition: str, args: argparse.Namespace,
                 seed: int) -> None:
        self.p, self.fillers, self.args = persona, fillers, args
        self.condition, self.kind, self.snr = parse_condition(condition)
        self.seed = seed
        self.playback = AgentPlayback()
        self.queue: list[tuple[np.ndarray, str]] = []  # utterances waiting to be spoken (audio, label)
        self.speaking: tuple[bytes, int, str] | None = None
        self.line_i = 0
        self.fillers_used = 0
        self.t_last_end: float | None = None
        self.awaiting_reply = False
        self.sim_latency: list[int] = []
        self.server_latency: list[int] = []
        self.events: dict[str, Any] = {"states": [], "tools": [], "interrupted": 0, "agent_text": [],
                                       "customer_text": []}
        self.result: dict[str, Any] | None = None
        self.error: str | None = None
        self.hung_up = False

    # ---------------- audio out ----------------
    def noisy(self, x: np.ndarray, label: str) -> tuple[bytes, int]:
        """Returns (pcm16 with noise, byte offset where the customer's speech ends).

        Latency is timed from the last voiced sample of the CLEAN line, so trailing TTS silence or noise does not
        shift the clock between conditions."""
        voiced = np.nonzero(np.abs(x) > 0.02 * (np.max(np.abs(x)) + 1e-9))[0]
        end = int(voiced[-1]) + 1 if voiced.size else len(x)
        x = x[: end + int(16000 * 0.08)]                       # trim TTS trailing silence (keep 80 ms)
        x = np.concatenate([x, np.zeros(int(16000 * 0.15), dtype=np.float32)])  # short tail for the noise
        seed = self.seed + zlib.crc32(label.encode()) % 10_000  # stable across processes
        return noise.to_pcm16(noise.mix(x, self.snr, self.kind, seed) if self.kind else x), end * 2

    def say(self, x: np.ndarray, label: str) -> None:
        self.queue.append((x, label))

    def next_scripted(self, now: float) -> None:
        lines = self.p["lines"]
        if self.line_i < len(lines):
            self.say(clip(self.p["id"], self.line_i), f"line{self.line_i}")
            self.line_i += 1
        elif self.fillers_used < 3:
            lang_fill = self.fillers[self.p["language"]]
            self.say(filler(self.p["language"], self.fillers_used % len(lang_fill)), f"filler{self.fillers_used}")
            self.fillers_used += 1

    def clip_turn_taking(self, now: float) -> None:
        """Scripted persona: answer after the agent finishes; interrupt on cue."""
        if self.speaking or self.queue:
            return
        pb = self.playback
        lines = self.p["lines"]
        cue = lines[self.line_i].get("barge_in_after_ms") if self.line_i < len(lines) else None
        if cue and pb.speaking(now) and pb.turn_start and (now - pb.turn_start) * 1000 >= cue:
            self.next_scripted(now)
            return
        gap = (600 + int(self.p.get("pause_before_ms", 400))) / 1000
        if pb.spoke_since_customer and not pb.speaking(now) and now - pb.play_end >= gap:
            pb.spoke_since_customer = False
            self.next_scripted(now)

    def next_frame(self, now: float) -> bytes:
        if not self.speaking and self.queue:
            x, label = self.queue.pop(0)
            data, end = self.noisy(x, label)
            self.speaking = (data, 0, end)
        if self.speaking:
            data, pos, end = self.speaking
            frame = data[pos:pos + FRAME_BYTES]
            if pos < end <= pos + FRAME_BYTES:  # the frame holding the last voiced sample
                self.t_last_end = now + (end - pos) / 2 / 16000
                self.awaiting_reply = True
            pos += FRAME_BYTES
            self.speaking = None if pos >= len(data) else (data, pos, end)
            return frame.ljust(FRAME_BYTES, b"\0")
        return b"\0" * FRAME_BYTES

    # ---------------- run ----------------
    async def run(self, url: str) -> dict[str, Any]:
        t0 = time.perf_counter()
        persona_live = None
        try:
            async with websockets.connect(url, max_size=2 ** 23) as ws:
                await ws.send(json.dumps({"type": "start", "policy_id": self.p["policy_id"],
                                          "backend": self.args.backend, "silence_ms": self.args.silence_ms}))
                if self.args.persona_mode == "live":
                    persona_live = LivePersona(self)
                    await persona_live.open()
                recv = asyncio.create_task(self.receiver(ws, persona_live))
                send = asyncio.create_task(self.sender(ws, persona_live))
                done, _ = await asyncio.wait([recv], timeout=self.args.max_call_s)
                if not done:
                    self.error = "timeout"
                    try:
                        await ws.send(json.dumps({"type": "hangup"}))
                        await asyncio.wait_for(recv, timeout=10)
                    except Exception:  # noqa: BLE001
                        pass
                send.cancel()
        except Exception as e:  # noqa: BLE001 – record and continue with the next call
            self.error = f"{type(e).__name__}: {e}"[:300]
        finally:
            if persona_live:
                await persona_live.close()
        return self.record(time.perf_counter() - t0)

    async def sender(self, ws, persona_live) -> None:
        t_next = time.perf_counter()
        idle_since = None
        while True:
            now = time.perf_counter()
            if persona_live is None:
                self.clip_turn_taking(now)
            frame = self.next_frame(now)
            await ws.send(frame)
            if persona_live is not None:
                await persona_live.feed_silence_if_idle(now)
            # hang up when the persona has nothing left to say and the agent has gone quiet
            exhausted = self.line_i >= len(self.p["lines"]) and self.fillers_used >= 3 and not self.speaking \
                and not self.queue
            if persona_live is None and exhausted and not self.playback.speaking(now):
                idle_since = idle_since or now
                if now - idle_since > 12 and not self.hung_up:
                    self.hung_up = True
                    await ws.send(json.dumps({"type": "hangup"}))
            else:
                idle_since = None
            t_next += FRAME_MS / 1000
            await asyncio.sleep(max(0, t_next - time.perf_counter()))

    async def receiver(self, ws, persona_live) -> None:
        async for msg in ws:
            now = time.perf_counter()
            if isinstance(msg, bytes):
                if self.playback.speaking(now):  # agent never stopped: continuation, not a reply to time
                    self.awaiting_reply = False
                elif self.awaiting_reply and self.t_last_end and now >= self.t_last_end:
                    self.sim_latency.append(round((now - self.t_last_end) * 1000))
                    self.awaiting_reply = False
                self.playback.on_audio(len(msg), now)
                if persona_live:
                    await persona_live.hear(msg)
                continue
            ev = json.loads(msg)
            t = ev.get("type")
            if t == "interrupted":
                self.events["interrupted"] += 1
                self.playback.flush(now)
            elif t == "state":
                self.events["states"].append(ev["state"])
            elif t == "tool":
                self.events["tools"].append({"name": ev["name"], "args": ev.get("args")})
            elif t == "turn":
                self.server_latency.append(ev["latency_ms"])
            elif t == "ready":
                self.events["backend"] = ev.get("backend")
                self.events["mock"] = ev.get("mock")
            elif t == "model":
                self.events["model"] = ev.get("model")
            elif t == "transcript" and ev.get("text"):
                key = "agent_text" if ev["role"] == "agent" else "customer_text"
                if ev.get("final"):
                    self.events[key].append(ev["text"])
                else:
                    self.events.setdefault(key + "_partial", []).append(ev["text"])
            elif t == "result":
                self.result = ev["result"]
                self.events["case"] = ev.get("case")
                return
            elif t == "error":
                self.error = ev.get("message")
                return

    def record(self, wall_s: float) -> dict[str, Any]:
        r = self.result or {}
        ev = self.events
        for k in ("agent_text", "customer_text"):  # Gemini sends partial captions; join them into one transcript
            if ev.get(k + "_partial"):
                ev[k] = ev[k] + ["".join(ev.pop(k + "_partial"))]
        return {
            "persona": self.p["id"], "policy_id": self.p["policy_id"], "language": self.p["language"],
            "condition": self.condition, "noise": self.kind, "snr_db": self.snr,
            "persona_mode": self.args.persona_mode, "backend": ev.get("backend") or self.args.backend,
            "model": ev.get("model"), "mock": bool(r.get("mock", ev.get("mock", self.args.backend == "mock"))),
            "expected": self.p["expected"],
            "outcome": r.get("outcome"), "rule_ids": r.get("rule_ids", []), "quotes": r.get("quotes", []),
            "beliefs": r.get("beliefs", []), "tokens_in": r.get("tokens_in", 0), "tokens_out": r.get("tokens_out", 0),
            "sim_latency_ms": self.sim_latency, "server_latency_ms": self.server_latency,
            "interrupted": ev["interrupted"], "states": ev["states"], "tools": ev["tools"],
            "case": ev.get("case"), "lines_spoken": self.line_i, "fillers": self.fillers_used,
            "wall_s": round(wall_s, 1), "error": self.error,
            "transcript": {"agent": ev["agent_text"], "customer": ev["customer_text"]},
        }


class LivePersona:
    """Persona voiced by a second Gemini Live session (v1 'second Gemini voice'). Needs GEMINI_API_KEY."""

    def __init__(self, run: CallRun) -> None:
        self.run = run
        self.buf: list[bytes] = []
        self.last_agent_audio = 0.0

    async def open(self) -> None:
        from google import genai
        from google.genai import types

        from app.ui.backends import api_key, live_model

        if os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in ("1", "true"):
            client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"],
                                  location=os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1"))
        else:
            key = api_key()
            if not key:
                raise RuntimeError("persona-mode live needs GEMINI_API_KEY (or Vertex: GOOGLE_GENAI_USE_VERTEXAI=TRUE)")
            client = genai.Client(api_key=key)
        self.types = types
        cfg = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=self.run.p["prompt"] + " You are answering a phone call from your bank. Reply only as "
            "this customer, in one or two short sentences, in your language. Never act as the bank.",
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=os.environ.get("PERSONA_VOICE", "Charon")))),
        )
        self.cm = client.aio.live.connect(model=live_model(client), config=cfg)
        self.s = await self.cm.__aenter__()
        self.task = asyncio.create_task(self.listen())

    async def listen(self) -> None:
        while True:
            async for msg in self.s.receive():
                sc = msg.server_content
                if not sc:
                    continue
                if sc.model_turn:
                    for p in sc.model_turn.parts or []:
                        if p.inline_data and p.inline_data.data:
                            self.buf.append(p.inline_data.data)
                if sc.turn_complete and self.buf:
                    x = resample(b"".join(self.buf), 24000, 16000)
                    self.buf.clear()
                    self.run.say(x, f"live{len(self.run.sim_latency)}")
                    self.run.line_i += 1

    async def hear(self, agent_pcm24: bytes) -> None:
        self.last_agent_audio = time.perf_counter()
        x = resample(agent_pcm24, 24000, 16000)
        await self.s.send_realtime_input(audio=self.types.Blob(data=noise.to_pcm16(x), mime_type="audio/pcm;rate=16000"))

    async def feed_silence_if_idle(self, now: float) -> None:
        if not self.run.playback.speaking(now):  # trailing silence lets the persona's VAD close the agent's turn
            await self.s.send_realtime_input(audio=self.types.Blob(data=b"\0" * FRAME_BYTES,
                                                                   mime_type="audio/pcm;rate=16000"))

    async def close(self) -> None:
        if hasattr(self, "task"):
            self.task.cancel()
        if hasattr(self, "cm"):
            try:
                await self.cm.__aexit__(None, None, None)
            except Exception:  # noqa: BLE001
                pass


# ------------------------------------------------------------------ local bridge
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_bridge(run_dir: pathlib.Path) -> tuple[subprocess.Popen, str]:
    """Own bridge per run with its own case store, so eval calls never land in the demo database."""
    port = free_port()
    env = {**os.environ, "UI_PORT": str(port), "CONSENTIQ_DB": str(run_dir / "cases.db"),
           "CONSENTIQ_OUT": str(run_dir / "var"), "UI_INGEST": "1"}
    log = open(run_dir / "bridge.log", "w")
    proc = subprocess.Popen([sys.executable, "-m", "app.ui.server"], cwd=ROOT, env=env, stdout=log, stderr=log)
    import httpx

    for _ in range(100):
        try:
            httpx.get(f"http://127.0.0.1:{port}/api/config", timeout=0.5)
            return proc, f"ws://127.0.0.1:{port}/ws/call"
        except httpx.HTTPError:
            time.sleep(0.1)
    proc.terminate()
    raise SystemExit(f"bridge did not start; see {run_dir / 'bridge.log'}")


async def main_async(args: argparse.Namespace) -> pathlib.Path:
    spec = load_personas()
    personas = spec["personas"]
    if args.personas != "all":
        want = set(args.personas.split(","))
        personas = [p for p in personas if p["id"] in want]
    conditions = args.conditions.split(",")
    for c in conditions:
        parse_condition(c)
    run_id = args.run_id or f"{dt.datetime.now():%Y%m%d_%H%M%S}_{args.backend}_{args.persona_mode}"
    run_dir = HERE / "results" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    proc, url = (None, args.bridge) if args.bridge else start_bridge(run_dir)
    jobs = [(p, c, i) for i, (p, c) in enumerate((p, c) for c in conditions for p in personas)]
    print(f"run {run_id}: {len(jobs)} calls · backend {args.backend} · persona {args.persona_mode} · {url}")
    sem = asyncio.Semaphore(args.concurrency)
    out = (run_dir / "calls.jsonl").open("w", encoding="utf-8")

    async def one(p, c, i):
        async with sem:
            rec = None
            for attempt in range(1, 4):  # retry only infrastructure failures (quota / handshake / dropped line)
                rec = await CallRun(p, spec["fillers"], c, args, seed=args.seed + i).run(url)
                rec["attempts"] = attempt
                if not rec["error"] or attempt == 3:
                    break
                print(f"  retry {p['id']} {c}: {rec['error'][:70]}")
                await asyncio.sleep(40)
            await asyncio.sleep(float(os.environ.get("EVAL_PAUSE_S", "10")))
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            ok = "OK " if rec["outcome"] == rec["expected"]["outcome"] else "MISS"
            print(f"  {ok} {p['id']:<17} {c:<10} -> {rec['outcome']} {rec['rule_ids']} "
                  f"lat {rec['sim_latency_ms']} {('ERR ' + rec['error']) if rec['error'] else ''}")

    try:
        await asyncio.gather(*(one(p, c, i) for p, c, i in jobs))
    finally:
        out.close()
        if proc:
            proc.terminate()
    meta = {"run_id": run_id, "backend": args.backend, "persona_mode": args.persona_mode, "conditions": conditions,
            "silence_ms": args.silence_ms, "seed": args.seed, "bridge": args.bridge or "local",
            "started": run_id[:15], "personas": [p["id"] for p in personas]}
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=1))
    return run_dir


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", default="mock", choices=["mock", "gemini_live", "adk_live"])
    ap.add_argument("--persona-mode", default="clips", choices=["clips", "live"])
    ap.add_argument("--personas", default="all", help="comma-separated persona ids, or all")
    ap.add_argument("--conditions", default="clean,traffic10,kitchen5")
    ap.add_argument("--concurrency", type=int, default=None, help="parallel calls (default 8 mock, 1 gemini)")
    ap.add_argument("--silence-ms", type=int, default=1200, help="agent end-of-speech silence window (senior pacing)")
    ap.add_argument("--max-call-s", type=float, default=300)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--bridge", help="ws:// URL of a running bridge; default starts a private one")
    ap.add_argument("--run-id")
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args()
    if args.concurrency is None:
        args.concurrency = 8 if args.backend == "mock" and args.persona_mode == "clips" else 1
    run_dir = asyncio.run(main_async(args))
    if not args.no_report:
        import report

        path = report.write_report(run_dir)
        print(f"\nreport: {path}")


if __name__ == "__main__":
    main()
