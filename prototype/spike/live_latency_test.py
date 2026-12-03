"""ConsentIQ Callback – Gemini Live latency + tool-call spike.

Streams each synthetic Hinglish test clip to a Gemini Live native-audio session in real time and measures:
  * latency_ms  = end of customer speech -> first agent audio byte   (includes the server's end-of-speech wait)
  * tool calls the model makes (record_belief / get_fact / book_callback)
  * input / output transcripts
Writes results/latency_<timestamp>.json and results/summary.md.

Setup: put your OWN key in consentiq-callback/.env as   GEMINI_API_KEY=...
Optional: LIVE_MODEL=<model id>   RUNS=2   (runs per clip per noise level)
"""
import asyncio, json, os, pathlib, statistics, time, wave, datetime
from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT = pathlib.Path(__file__).resolve().parent
load_dotenv(ROOT.parent / ".env")
API_KEY = os.environ.get("GEMINI_API_KEY")
RUNS = int(os.environ.get("RUNS", "2"))
CHUNK_MS = 20

SYSTEM = (
    "You are ConsentIQ, an AI assistant calling on behalf of the customer's bank for the RBI 30-day post-sale "
    "feedback call about a ULIP bought on 14 Nov. Speak short, warm sentences in the customer's language "
    "(Hindi, English or Hinglish). Never ask for account numbers, PAN or OTP. "
    "Whenever the customer states a belief about the product (returns, guarantee, lock-in, when they need the money), "
    "call record_belief. State product facts ONLY using get_fact. If the customer asks for a human, call book_callback "
    "and tell them an officer will call. Product facts: ULIP, returns are market-linked (not guaranteed), 5-year lock-in."
)
TOOLS = [types.Tool(function_declarations=[
    types.FunctionDeclaration(name="record_belief", description="Log a customer belief with a verbatim quote.",
        parameters=types.Schema(type="OBJECT", properties={
            "slot": types.Schema(type="STRING", description="belief_guaranteed | liquidity_need_months | understood_lockin | understood_charges"),
            "value": types.Schema(type="STRING"), "verbatim_quote": types.Schema(type="STRING")}, required=["slot", "value"])),
    types.FunctionDeclaration(name="get_fact", description="Return the approved wording for a product fact.",
        parameters=types.Schema(type="OBJECT", properties={"fact_id": types.Schema(type="STRING", description="returns | lockin | charges")}, required=["fact_id"])),
    types.FunctionDeclaration(name="book_callback", description="Book an officer call-back for the customer.",
        parameters=types.Schema(type="OBJECT", properties={"reason": types.Schema(type="STRING")}, required=["reason"])),
])]
FACTS = {"returns": "Returns are market-linked and NOT guaranteed (fact sheet v3).",
         "lockin": "The policy has a 5-year lock-in (fact sheet v3).",
         "charges": "Premium allocation and fund management charges apply (fact sheet v3)."}


def pick_model(client):
    if os.environ.get("LIVE_MODEL"):
        return os.environ["LIVE_MODEL"]
    live = []
    for m in client.models.list():
        acts = getattr(m, "supported_actions", None) or []
        if "bidiGenerateContent" in acts:
            live.append(m.name.replace("models/", ""))
    print("Live-capable models:", live)
    for pref in ("3.8-live", "native-audio", "live"):
        for n in live:
            if pref in n:
                return n
    raise SystemExit("No Live model found – set LIVE_MODEL in .env")


def load_pcm(path):
    with wave.open(str(path)) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1
        return w.readframes(w.getnframes())


async def run_one(client, model, clip):
    pcm = load_pcm(clip)
    step = 16000 * 2 * CHUNK_MS // 1000
    cfg = types.LiveConnectConfig(
        response_modalities=["AUDIO"], system_instruction=SYSTEM, tools=TOOLS,
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig())
    res = {"clip": clip.name, "tools": [], "in_text": "", "out_text": ""}
    t_setup = time.perf_counter()
    async with client.aio.live.connect(model=model, config=cfg) as s:
        res["setup_ms"] = round((time.perf_counter() - t_setup) * 1000)
        t_end_speech = {}
        first_audio = {}

        async def sender():
            for i in range(0, len(pcm), step):
                await s.send_realtime_input(audio=types.Blob(data=pcm[i:i + step], mime_type="audio/pcm;rate=16000"))
                await asyncio.sleep(CHUNK_MS / 1000)
            t_end_speech["t"] = time.perf_counter()
            silence = b"\x00" * step
            for _ in range(60):  # 1.2 s of trailing silence so server VAD can close the turn
                if "t" in first_audio:
                    break
                await s.send_realtime_input(audio=types.Blob(data=silence, mime_type="audio/pcm;rate=16000"))
                await asyncio.sleep(CHUNK_MS / 1000)
            await s.send_realtime_input(audio_stream_end=True)

        async def receiver():
            got_audio_after_tools = False
            while True:
                async for msg in s.receive():
                    if msg.tool_call:
                        resps = []
                        for fc in msg.tool_call.function_calls:
                            res["tools"].append({"name": fc.name, "args": dict(fc.args or {})})
                            out = {"ok": True}
                            if fc.name == "get_fact":
                                out = {"text": FACTS.get((fc.args or {}).get("fact_id", ""), "unknown fact")}
                            if fc.name == "book_callback":
                                out = {"slot": "today 5 pm"}
                            resps.append(types.FunctionResponse(id=fc.id, name=fc.name, response=out))
                        await s.send_tool_response(function_responses=resps)
                    sc = msg.server_content
                    if sc:
                        if sc.input_transcription and sc.input_transcription.text:
                            res["in_text"] += sc.input_transcription.text
                        if sc.output_transcription and sc.output_transcription.text:
                            res["out_text"] += sc.output_transcription.text
                        if sc.model_turn:
                            for p in sc.model_turn.parts or []:
                                if p.inline_data and p.inline_data.data and "t" not in first_audio:
                                    first_audio["t"] = time.perf_counter()
                        if sc.turn_complete and "t" in first_audio:
                            return
        try:
            await asyncio.wait_for(asyncio.gather(sender(), receiver()), timeout=45)
        except asyncio.TimeoutError:
            res["error"] = "timeout"
        if "t" in first_audio and "t" in t_end_speech:
            res["latency_ms"] = round((first_audio["t"] - t_end_speech["t"]) * 1000)
    return res


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


async def main():
    if not API_KEY:
        raise SystemExit("Missing GEMINI_API_KEY in consentiq-callback/.env")
    client = genai.Client(api_key=API_KEY)
    model = pick_model(client)
    print("Using model:", model)
    clips = sorted((ROOT / "audio").glob("*.wav"))
    rows = []
    for r in range(RUNS):
        for c in clips:
            try:
                row = await run_one(client, model, c)
            except Exception as e:  # keep going; record the failure honestly
                row = {"clip": c.name, "error": repr(e)[:300]}
            row["run"] = r + 1
            rows.append(row)
            print(json.dumps({k: row.get(k) for k in ("clip", "run", "latency_ms", "setup_ms", "error")}, ensure_ascii=False),
                  "| tools:", [t["name"] for t in row.get("tools", [])])
    out = ROOT / "results"; out.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    (out / f"latency_{stamp}.json").write_text(json.dumps({"model": model, "rows": rows}, ensure_ascii=False, indent=1))
    lines = [f"# ConsentIQ Callback – Gemini Live spike ({stamp})", "",
             f"Model: `{model}` via Gemini API (AI Studio endpoint), from India. Inputs: synthetic Hinglish TTS clips (macOS voice Lekha), "
             "clean and with synthetic noise at 10 dB / 5 dB SNR. Latency = end of customer speech -> first agent audio byte "
             "(includes the server's end-of-speech detection wait).", "",
             "| Condition | N | p50 ms | p95 ms | tool-call rate |", "|---|---|---|---|---|"]
    for cond in ("clean", "snr10", "snr5", "all"):
        sel = [r for r in rows if cond == "all" or r["clip"].endswith(f"_{cond}.wav")]
        lat = [r["latency_ms"] for r in sel if "latency_ms" in r]
        tool_rate = sum(1 for r in sel if r.get("tools")) / len(sel) if sel else 0
        lines.append(f"| {cond} | {len(lat)}/{len(sel)} | {pct(lat, .5)} | {pct(lat, .95)} | {tool_rate:.0%} |")
    errs = [r for r in rows if "error" in r]
    lines += ["", f"Errors/timeouts: {len(errs)}", "", "## Sample transcripts", ""]
    for r in rows[:5]:
        lines.append(f"- **{r['clip']}** – heard: _{r.get('in_text','').strip()}_ → said: _{r.get('out_text','').strip()}_ · tools: {[t['name'] for t in r.get('tools', [])]}")
    (out / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    asyncio.run(main())
