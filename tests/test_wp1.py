"""WP1 voice agent: ADK backend event handling (fake Live stream), tools/rules, post-call agreement, prompt,
and a real A2A campaign through the voice server with simulated customers (no API key needed)."""
import asyncio
import json
import os
import subprocess
import sys
import time
from types import SimpleNamespace as NS

import httpx
import numpy as np
import pytest

from app.ui.standin_agent import new_call
from app.voice import agent, post_call
from app.voice.backend import AdkLiveBackend
from app.voice.campaigns import CampaignQueue
from app.voice.server import artifact

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def loud(ms=200):
    t = np.arange(int(16000 * ms / 1000)) / 16000
    return (np.sin(2 * np.pi * 220 * t) * 12000).astype("<i2").tobytes()


def quiet(ms=200):
    return b"\0" * (16000 * 2 * ms // 1000)


class FakeLRQ:
    def __init__(self):
        self.blobs, self.closed, self.stream_ends = [], False, 0

    def send_realtime(self, blob):
        self.blobs.append(blob)

    def send_audio_stream_end(self):
        self.stream_ends += 1

    def close(self):
        self.closed = True


def ev(**kw):
    base = dict(usage_metadata=None, interrupted=None, input_transcription=None, output_transcription=None,
                content=None, turn_complete=None)
    return NS(**{**base, **kw})


def audio_ev(n=960):
    return ev(content=NS(parts=[NS(inline_data=NS(data=b"\1\0" * n, mime_type="audio/pcm;rate=24000"))]))


def tr(text, finished=False):
    return NS(text=text, finished=finished)


def run_scripted_call(policy_id, steps, silence_ms=300):
    """Drive AdkLiveBackend.drive with a fake ADK event stream; tools run like ADK would run them."""
    call = new_call(policy_id)
    sent_json, sent_audio = [], []

    async def sj(m):
        sent_json.append(m)

    async def sa(b):
        sent_audio.append(b)

    async def main():
        be = AdkLiveBackend(call, sj, sa, silence_ms=silence_ms)
        be.model = "fake-live"
        tools = {f.__name__: f for f in agent.make_tools(call, be._on_tool)}
        inbox: asyncio.Queue = asyncio.Queue()

        async def events():
            for step in steps:
                if step[0] == "say":          # customer speaks then pauses (feeds the VAD/latency clock)
                    await inbox.put(loud(400))
                    for _ in range(4):
                        await inbox.put(quiet(100))
                    await asyncio.sleep(0.05)
                elif step[0] == "tool":
                    await tools[step[1]](**step[2])
                else:
                    yield step[1]
                await asyncio.sleep(0)

        res = await be.drive(inbox, FakeLRQ(), events())
        return be, res

    be, res = asyncio.run(main())
    return be, res, sent_json, sent_audio


GUARANTEED_FD = [
    ("ev", audio_ev()), ("ev", ev(output_transcription=tr("Namaste Prakash ji, main bank ki AI assistant"))),
    ("ev", ev(output_transcription=tr("Namaste Prakash ji, main bank ki AI assistant hoon.", True))),
    ("ev", ev(turn_complete=True)),
    ("say",), ("ev", ev(input_transcription=tr("Main Prakash Patel, November mein ULIP liya", True))),
    ("tool", "verify_soft", {"name": "Prakash Patel", "product": "ULIP", "purchase_month": "November"}),
    ("ev", audio_ev()),
    ("say",), ("ev", ev(input_transcription=tr("RM ne bola FD jaisa hai, aath percent guaranteed", True))),
    ("tool", "record_belief", {"slot": "belief_guaranteed", "value": "true",
                               "verbatim_quote": "RM ne bola FD jaisa hai, aath percent guaranteed"}),
    ("tool", "get_policy_facts", {}),
    ("ev", audio_ev()), ("ev", ev(interrupted=True)),           # customer barges in
    ("say",), ("ev", ev(input_transcription=tr("Achha? guaranteed nahi hai?", True))),
    ("ev", audio_ev()),
    ("say",), ("ev", ev(input_transcription=tr("Paanch saal ka lock-in hai", True))),
    ("tool", "record_belief", {"slot": "understood_lockin", "value": "true", "verbatim_quote": "Paanch saal"}),
    ("tool", "record_belief", {"slot": "understood_charges", "value": "true", "verbatim_quote": "charges katte"}),
    ("tool", "book_callback", {"reason": "customer was told returns are guaranteed"}),
    ("tool", "free_look_status", {}),
    ("tool", "end_call", {"reason": "completed"}),
    ("ev", audio_ev()),
    ("ev", ev(usage_metadata=NS(prompt_token_count=1200, candidates_token_count=300, thoughts_token_count=0))),
    ("ev", ev(turn_complete=True)),
    ("ev", audio_ev()),  # never reached: the call ends at the turn_complete after end_call
]


def test_adk_backend_full_call_from_events(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    be, res, js, audio = run_scripted_call("POL-26005", GUARANTEED_FD)
    types = [m["type"] for m in js]
    states = [m["state"] for m in js if m["type"] == "state"]
    assert states[0] == "DISCLOSURE" and "IDENTITY" in states and "TEACH_BACK" in states and states[-1] == "CLOSE"
    assert types.count("interrupted") == 1 and res["interruptions"] == 1
    assert len(audio) == 5 and res["ended"] == "completed"
    assert res["outcome"] == "POSSIBLE_DISPUTE" and "BELIEF_GUARANTEED" in res["rule_ids"]
    assert res["quotes"][0].startswith("RM ne bola") and res["callback_booked"] is True
    assert res["latency_ms"] and all(0 <= x < 5000 for x in res["latency_ms"])
    assert (res["tokens_in"], res["tokens_out"]) == (1200, 300)
    assert [t["role"] for t in res["transcript"]][:2] == ["agent", "customer"]
    assert "post_call_check" not in res  # no credentials -> no Flash pass, never a fake "agrees"
    assert res["backend"] == "adk_live" and res["mock"] is False
    final_agent = [m for m in js if m["type"] == "transcript" and m["role"] == "agent" and m["final"]]
    assert final_agent[0]["text"] == ""  # partial already shown; UI keeps the streamed caption


def test_adk_backend_hangup_before_speaking_is_unreached():
    be, res, js, _ = run_scripted_call("POL-26007", [("ev", audio_ev())])
    # event stream ends without end_call -> session closed; customer never spoke
    assert res["outcome"] == "UNREACHED" and res["ended"] == "session_closed"


def test_post_call_compare_agrees_and_disagrees():
    call = new_call("POL-26005")
    call.record_belief("belief_guaranteed", "true", "FD jaisa guaranteed")
    agree = post_call.compare(call, {"belief_guaranteed": True, "quotes": ["FD jaisa"]})
    assert agree["agrees"] is True and agree["post_rules"] == ["BELIEF_GUARANTEED"]
    disagree = post_call.compare(call, {"belief_guaranteed": False})
    assert disagree["agrees"] is False and disagree["live_rules"] == ["BELIEF_GUARANTEED"]
    months = post_call.beliefs_from_extraction({"liquidity_need_months": 24.0, "understood_lockin": None})
    assert months == [{"slot": "liquidity_need_months", "value": "24"}]


def test_instruction_has_script_pacing_and_no_template_braces():
    text = agent.instruction(new_call("POL-26005"))
    for must in ("DISCLOSURE", "verify_soft", "TEACH-BACK", "record_belief", "NEVER ask for account numbers",
                 "stop at once", "Hinglish"):
        assert must in text
    assert "{" not in agent.VOICE_RULES and "}" not in agent.VOICE_RULES


def test_agent_builds_with_adk_tools():
    a = agent.build_agent(new_call("POL-26005"), lambda *a: asyncio.sleep(0), model="fake-live")
    assert sorted(t.__name__ for t in a.tools) == sorted(
        ["get_policy_facts", "verify_soft", "record_belief", "free_look_status", "book_callback", "end_call"])


def test_artifact_strips_transcript_and_queue_claims_once():
    res = {"policy_id": "POL-1", "outcome": "CONFIRMED", "transcript": [{"role": "customer", "text": "x"}],
           "beliefs": [], "quotes": [], "rule_ids": [], "latency_ms": [700], "tokens_in": 1, "tokens_out": 1,
           "backend": "adk_live", "mock": False, "phone": "999"}
    art = artifact(res, "sim")
    assert "transcript" not in art and "phone" not in art and art["channel"] == "sim"

    async def main():
        q = CampaignQueue()
        fut = q.expect("C1", "POL-1")
        assert q.claim({"policy_id": "POL-2"}) is None
        assert q.claim(res)["campaign_id"] == "C1" and (await fut)["outcome"] == "CONFIRMED"
        assert q.claim(res) is None  # second result for the same policy goes to WEB-CALLS as usual
    asyncio.run(main())


# ---------------- A2A: planner -> real voice server -> simulated customers -> push receiver ----------------
@pytest.fixture
def voice_servers(monkeypatch, tmp_path):
    from tests.conftest import _free_port, _wait

    vport, rport = _free_port(), _free_port()
    env = {**os.environ, "VOICE_PORT": str(vport), "PUSH_RECEIVER_PORT": str(rport), "VOICE_BACKEND": "mock",
           "VOICE_CHANNEL": "auto", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "GOOGLE_GENAI_USE_VERTEXAI": ""}
    log = open(tmp_path / "voice.log", "w")
    procs = [subprocess.Popen([sys.executable, "-m", "app.voice.server"], cwd=ROOT, env=env, stdout=log, stderr=log),
             subprocess.Popen([sys.executable, "-m", "app.planner.push_receiver"], cwd=ROOT, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    try:
        _wait(f"http://127.0.0.1:{vport}/.well-known/agent-card.json")
        _wait(f"http://127.0.0.1:{rport}/healthz")
        monkeypatch.setenv("VOICE_AGENT_URL", f"http://127.0.0.1:{vport}")
        monkeypatch.setenv("PUSH_RECEIVER_URL", f"http://127.0.0.1:{rport}/a2a/push")
        yield vport
    finally:
        for p in procs:
            p.terminate()
            p.wait(timeout=10)


def test_a2a_campaign_through_voice_server(voice_servers):
    from app.planner import a2a_client, config

    card = httpx.get(f"http://127.0.0.1:{voice_servers}/.well-known/agent-card.json").json()
    assert card["name"] == "ConsentIQ Callback Voice Agent" and card["capabilities"]["pushNotifications"]
    ids = ["POL-26012", "POL-99999"]  # persona "refuses" (short call); the second has no simulated customer
    sent = asyncio.run(a2a_client.send_campaign(config.voice_agent_url(), "C-WP1", ids,
                                                config.push_receiver_url(), "test-token"))
    task = {}
    for _ in range(600):
        task = asyncio.run(a2a_client.fetch_task(config.voice_agent_url(), sent["task_id"]))
        if task["state"].endswith("COMPLETED"):
            break
        time.sleep(0.2)
    assert task["state"].endswith("COMPLETED"), task
    arts = {a["policy_id"]: a for a in task["results"]}
    assert arts["POL-99999"]["outcome"] == "UNREACHED" and arts["POL-99999"]["channel"] == "sim"
    sim = arts["POL-26012"]
    assert sim["channel"] == "sim" and sim["backend"] == "mock" and sim["mock"] is True
    assert sim["persona"] == "refuses" and sim["outcome"] in ("REFUSED", "CONFIRMED", "UNREACHED", "HUMAN_REVIEW")
    assert "transcript" not in sim
    queue = httpx.get(f"http://127.0.0.1:{voice_servers}/api/queue").json()
    assert queue["queue"] == [] and queue["backend"] == "mock"


def test_direct_engine_runs_each_tool_once_and_flushes_turns(monkeypatch):
    """VOICE_ENGINE=direct: fake Gemini Live session; a duplicated tool call id must run once, answered once."""
    import contextlib

    from app.voice import backend as B

    T = NS
    fc = T(id="fc-1", name="verify_soft", args={"name": "Prakash Patel", "product": "ULIP", "purchase_month": "November"})

    def msg(**kw):
        sc = kw.pop("sc", None)
        return T(usage_metadata=kw.get("usage"), tool_call=kw.get("tool_call"), server_content=sc)

    def sc(**kw):
        base = dict(interrupted=None, input_transcription=None, output_transcription=None, model_turn=None,
                    turn_complete=None)
        return T(**{**base, **kw})

    audio = T(parts=[T(inline_data=T(data=b"\1\0" * 480, mime_type="audio/pcm;rate=24000"))])
    script = [
        [msg(sc=sc(model_turn=audio)), msg(sc=sc(output_transcription=T(text="Namaste"))), msg(sc=sc(turn_complete=True))],
        [msg(sc=sc(input_transcription=T(text="Main Prakash"))), msg(tool_call=T(function_calls=[fc])),
         msg(tool_call=T(function_calls=[fc])),
         msg(tool_call=T(function_calls=[T(id="fc-2", name="end_call", args={"reason": "completed"})])),  # refused: no free-look yet
         msg(tool_call=T(function_calls=[T(id="fc-3", name="free_look_status", args={})])),
         msg(tool_call=T(function_calls=[T(id="fc-4", name="end_call", args={"reason": "completed"})])),
         msg(sc=sc(model_turn=audio)), msg(usage=T(prompt_token_count=100, response_token_count=20)),
         msg(sc=sc(turn_complete=True))],
    ]

    class FakeSession:
        def __init__(self):
            self.tool_responses, self.audio, self.ends = [], 0, 0

        async def send_client_content(self, **kw):
            pass

        async def send_realtime_input(self, audio=None, audio_stream_end=None, activity_start=None, activity_end=None):
            self.audio += audio is not None
            self.ends += bool(audio_stream_end)

        async def send_tool_response(self, function_responses):
            self.tool_responses.extend(function_responses)

        async def receive(self):
            turn = script.pop(0) if script else []
            for m in turn:
                yield m
            if not turn:
                await asyncio.sleep(10)

    sess = FakeSession()

    class FakeClient:
        class aio:
            class live:
                @staticmethod
                @contextlib.asynccontextmanager
                async def connect(model, config):
                    assert config.tools and "TEACH-BACK" in config.system_instruction
                    yield sess

    monkeypatch.setattr(B.settings, "client", lambda **kw: FakeClient())

    async def no_post_call(*a):
        return None
    monkeypatch.setattr(B.post_call, "run", no_post_call)
    monkeypatch.setattr(B.settings, "auth_mode", lambda: "api_key")
    monkeypatch.setattr(B.settings, "live_model", lambda: "fake-live")
    monkeypatch.setenv("VOICE_ENGINE", "direct")
    call = new_call("POL-26005")
    js = []

    async def sj(m):
        js.append(m)

    async def sa(b):
        js.append({"type": "audio"})

    async def main():
        be = B.AdkLiveBackend(call, sj, sa, silence_ms=300)
        inbox: asyncio.Queue = asyncio.Queue()
        return await be.run(inbox)

    res = asyncio.run(main())
    assert [r.id for r in sess.tool_responses] == ["fc-1", "fc-2", "fc-3", "fc-4"]  # duplicate id answered once
    assert sess.tool_responses[1].response["ok"] is False                   # must tell free-look days first
    assert call.tools_called.count("verify_soft") == 1 and call.verified is True
    assert res["engine"] == "direct" and res["ended"] == "completed" and res["tokens_in"] == 100
    assert [t["role"] for t in res["transcript"]] == ["agent", "customer"]  # customer flushed before tools


def test_direct_engine_local_turns_send_only_speech_with_activity_marks(monkeypatch):
    from google.genai import types

    from app.voice import backend as B

    monkeypatch.setenv("VOICE_TURNS", "local")
    be = B.AdkLiveBackend(new_call("POL-26005"), None, None, silence_ms=300)
    d = B.DirectLive(be)
    blob = lambda pcm: types.Blob(data=pcm, mime_type="audio/pcm;rate=16000")  # noqa: E731
    for _ in range(30):                             # a call starts quiet (the agent speaks first): 0.6 s of room noise
        d.send_realtime(blob(quiet(20)))            # silence before speech: buffered, not sent
    assert d.out.empty()
    for _ in range(15):
        d.send_realtime(blob(loud(20)))
    for _ in range(20):
        d.send_realtime(blob(quiet(20)))            # 400 ms quiet > 300 ms window -> end of turn
    kinds = []
    while not d.out.empty():
        kinds.append(d.out.get_nowait()[0])
    assert kinds[0] == "start" and kinds[-1] == "stop" and kinds.count("start") == 1
    assert 10 < kinds.count("audio") <= 25 + 15 + 20   # pre-roll + speech + trailing quiet up to the end mark



def test_compliance_identity_callback_reason_and_free_look():
    from app.voice.agent import instruction

    call = new_call("POL-26005")
    text = instruction(call)
    assert "NEVER say the product" in text and "forbidden" in text and "Sahyog Bank" in text
    assert "fact_sheet_version: FS-ULIP" in text and "Aapko is product ke baare mein kya bataya gaya tha?" in text
    # callback reason is a code, never the model's sentence
    call.record_belief("belief_guaranteed", "true", "FD jaisa guaranteed")
    assert call.book_callback("customer requested human officer")["reason"] == "belief_mismatch"
    other = new_call("POL-26006")
    other.verify_soft(name="Someone Else")
    assert other.book_callback("whatever")["reason"] == "identity_failed"
    assert new_call("POL-26006").book_callback("customer_request")["reason"] == "customer_request"
    # verified customer must hear free-look days before the call ends
    ok = new_call("POL-26006")
    ok.verify_soft(name="Asha Singh", product="ULIP", purchase_month="November")
    ok.call_tool("end_call", {"reason": "completed"})
    assert ok.ended is None
    ok.call_tool("free_look_status", {})
    assert ok.call_tool("end_call", {"reason": "completed"})["ok"] and ok.ended == "completed"


def test_transient_live_errors_are_retried_not_fatal():
    from app.voice.backend import is_transient

    assert is_transient(RuntimeError("1011 None. Resource exhausted. Please try again later."))
    assert is_transient(TimeoutError("timed out during opening handshake"))
    assert is_transient(RuntimeError("received 1006 abnormal closure"))
    assert not is_transient(ValueError("slot must be one of belief_guaranteed"))


def test_vad_ends_the_turn_in_a_noisy_room():
    """A steady -34 dBFS room noise used to keep the fixed-level detector 'speaking' forever."""
    import numpy as np

    from app.ui.vad import EnergyVAD

    rng = np.random.default_rng(1)

    def chunk(seconds, dbfs):
        n = int(16000 * seconds)
        x = rng.standard_normal(n)
        x = x / np.sqrt(np.mean(x * x)) * (10 ** (dbfs / 20)) * 32768
        return np.clip(x, -32768, 32767).astype(np.int16).tobytes()

    v = EnergyVAD(threshold_dbfs=-40, silence_ms=800, min_speech_ms=300)
    ev = []
    for pcm in (chunk(2, -34), chunk(2, -16), chunk(2, -34)):  # noise, speech, noise
        ev += v.feed(pcm)
    assert ev == ["start", "end"], ev
