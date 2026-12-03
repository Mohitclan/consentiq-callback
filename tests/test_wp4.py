"""WP4: UI bridge, stand-in rules, VAD, noise mixing and eval metrics (no API key needed)."""
import json
import sys

import numpy as np
import pytest
from starlette.testclient import TestClient

from app.ui import server
from app.ui.standin_agent import new_call
from app.ui.vad import EnergyVAD

sys.path.insert(0, str(server.STATIC.parent.parent.parent / "eval"))
import noise  # noqa: E402
import report  # noqa: E402


# ---------------- VAD ----------------
def _tone(ms, amp=0.3, rate=16000):
    t = np.arange(rate * ms // 1000) / rate
    return (np.sin(2 * np.pi * 220 * t) * amp * 32767).astype("<i2").tobytes()


def test_vad_start_and_end_respect_silence_window():
    vad = EnergyVAD(silence_ms=600)
    t = 0.0
    events = []
    for chunk, ms in ((_tone(500), 500), (b"\0" * 32 * 400, 400), (b"\0" * 32 * 300, 300)):
        events += [(e, round(t + ms / 1000, 2)) for e in vad.feed(chunk, now=t)]
        t += ms / 1000
    assert [e for e, _ in events] == ["start", "end"]  # end only after 600 ms of quiet (not after 400)


def test_vad_ignores_short_clicks():
    vad = EnergyVAD(min_speech_ms=160)
    assert vad.feed(_tone(60) + b"\0" * 32 * 500, now=0) == []


# ---------------- stand-in rules ----------------
def test_rules_guaranteed_belief_is_possible_dispute():
    c = new_call("POL-26005")  # ULIP, not guaranteed
    c.record_belief("belief_guaranteed", "true", "FD jaisa hai, 8% guaranteed")
    c.record_belief("belief_guaranteed", "false", "ab samjha")  # corrected later: first capture is the evidence
    assert c.rule_ids() == ["BELIEF_GUARANTEED"] and c.outcome() == "POSSIBLE_DISPUTE"
    assert c.quotes[0] == "FD jaisa hai, 8% guaranteed"


def test_rules_need_before_lockin_and_age_band():
    c = new_call("POL-26008")  # ULIP, 5-year lock-in
    c.record_belief("liquidity_need_months", "12", "next year for the wedding")
    assert "NEED_LT_LOCKIN" in c.rule_ids()
    old = new_call("POL-26020")  # 83, ULIP
    assert "AGE_OUT_OF_BAND" in old.rule_ids() and old.outcome() == "HUMAN_REVIEW"


def test_annuity_guaranteed_belief_is_not_a_dispute_and_teachback_fail_is_confused():
    c = new_call("POL-26007")  # annuity: pension really is guaranteed
    c.record_belief("belief_guaranteed", "true", "fixed pension for life")
    c.record_belief("understood_lockin", "true")
    assert c.outcome() == "CONFIRMED"
    c.record_belief("understood_charges", "false", "koi charge nahi hai")
    assert c.outcome() == "CONFUSED"


def test_outcomes_refused_callback_and_soft_identity():
    c = new_call("POL-26006")
    c.end_call("refused")
    assert c.outcome() == "REFUSED"
    c = new_call("POL-26006")
    c.book_callback("customer asked for a human")
    assert c.outcome() == "HUMAN_REVIEW"
    assert new_call("POL-26006").verify_soft(name="Asha Singh", product="ULIP", purchase_month="November")["verified"]
    assert not new_call("POL-26006").verify_soft(name="Someone Else", product="ULIP")["verified"]
    assert new_call("POL-26006").call_tool("record_belief", {"slot": "pin_code", "value": "1"})["ok"] is False


def test_free_look_mutual_fund_does_not_apply():
    assert new_call("POL-26009").free_look_status()["applies"] is False


# ---------------- bridge ----------------
def test_ws_rejects_unknown_policy():
    with TestClient(server.app) as tc, tc.websocket_connect("/ws/call") as ws:
        ws.send_text(json.dumps({"type": "start", "policy_id": "POL-NOPE", "backend": "mock"}))
        assert json.loads(ws.receive_text())["type"] == "error"


def test_ws_mock_call_hangup_returns_contract_result():
    with TestClient(server.app) as tc, tc.websocket_connect("/ws/call") as ws:
        ws.send_text(json.dumps({"type": "start", "policy_id": "POL-26005", "backend": "mock"}))
        ready = json.loads(ws.receive_text())
        assert ready["type"] == "ready" and ready["mock"] is True
        while True:  # wait for the agent's first audio, then hang up
            msg = ws.receive()
            if msg.get("bytes"):
                break
        ws.send_text(json.dumps({"type": "hangup"}))
        while True:
            msg = ws.receive()
            if msg.get("text") and json.loads(msg["text"])["type"] == "result":
                res = json.loads(msg["text"])["result"]
                break
    assert res["policy_id"] == "POL-26005" and res["mock"] is True
    assert res["outcome"] == "UNREACHED"  # hung up before saying anything
    assert set(["beliefs", "quotes", "rule_ids", "latency_ms", "tokens_in", "tokens_out"]) <= set(res)


def test_api_lists_policies_and_cases():
    with TestClient(server.app) as tc:
        assert len(tc.get("/api/policies").json()["policies"]) == 24
        assert tc.get("/api/cases").json() == {"cases": []}
        assert tc.get("/api/config").json()["backends"]["mock"] is True
        assert tc.get("/").status_code == 200


def test_web_call_is_saved_and_opens_a_case():
    stored = server.save_web_call({"policy_id": "POL-26005", "outcome": "POSSIBLE_DISPUTE", "beliefs": [],
                                   "quotes": ["8% guaranteed"], "rule_ids": ["BELIEF_GUARANTEED"], "latency_ms": [900],
                                   "tokens_in": 0, "tokens_out": 0, "mock": True}, [950])
    assert stored["stored"] == 1 and stored["cases"]
    with TestClient(server.app) as tc:
        case = tc.get(f"/api/cases/{stored['cases'][0]}").json()
        assert case["quotes"] == ["8% guaranteed"] and case["customer_name"] == "Prakash Patel"
        assert tc.get("/api/calls").json()["web_calls"][0]["client_latency_ms"] == [950]


# ---------------- noise + eval metrics ----------------
@pytest.mark.parametrize("kind", ["traffic", "kitchen"])
@pytest.mark.parametrize("snr", [10, 5])
def test_noise_mix_hits_target_snr(kind, snr):
    t = np.arange(16000 * 2) / 16000
    speech = np.sin(2 * np.pi * 180 * t) * 8000 * (np.sin(2 * np.pi * 1.5 * t) > 0)
    mixed = noise.mix(speech, snr, kind, seed=1)
    assert abs(noise.measured_snr(speech, mixed) - snr) < 0.1
    assert np.array_equal(mixed, noise.mix(speech, snr, kind, seed=1))  # reproducible


def test_report_metrics():
    def row(exp, got, rules=(), exp_rules=(), lat=(1000,)):
        return {"expected": {"outcome": exp, "rule_ids": list(exp_rules)}, "outcome": got, "rule_ids": list(rules),
                "sim_latency_ms": list(lat), "server_latency_ms": [], "tokens_in": 10, "tokens_out": 5}
    m = report.metrics([
        row("POSSIBLE_DISPUTE", "POSSIBLE_DISPUTE", ["BELIEF_GUARANTEED"], ["BELIEF_GUARANTEED"], (800,)),
        row("POSSIBLE_DISPUTE", "CONFIRMED", [], ["NEED_LT_LOCKIN"], (1200,)),
        row("CONFIRMED", "POSSIBLE_DISPUTE", ["BELIEF_GUARANTEED"]),
        row("CONFIRMED", "CONFIRMED"),
        {**row("REFUSED", None), "error": "timeout"},
    ])
    assert (m["disputes_caught"], m["disputes_expected"]) == (1, 2)
    assert (m["false_disputes"], m["non_disputes"]) == (1, 2)
    assert (m["rules_found"], m["rules_expected"]) == (1, 2)
    assert m["errors"] == 1 and m["latency_p50"] == 1000


def test_simple_page_is_default_and_console_kept():
    from starlette.testclient import TestClient

    from app.ui.server import app

    c = TestClient(app)
    assert "The bank's AI will call you" in c.get("/").text
    assert "Dossier" in c.get("/console").text and 'href="/"' in c.get("/console").text
    assert c.get("/static/simple.js").status_code == 200
