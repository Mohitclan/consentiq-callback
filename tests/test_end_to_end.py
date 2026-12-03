"""Golden path for WP3 with the mock voice agent: sample -> A2A campaign -> pushed results -> cases ->
officer checks -> decision -> audit pack -> half-yearly report."""
import asyncio
import datetime as dt
import json
import os
import pathlib
import time

import httpx

from app.planner import case_store, tools


def _wait_done(campaign_id, n):
    st = None
    for _ in range(150):
        st = asyncio.run(tools.campaign_status(campaign_id))
        if st["status"] == "completed" and st["finished"] == n:
            return st
        time.sleep(0.1)
    raise AssertionError(f"campaign not finished: {st}")


def test_golden_path(servers):
    sample = tools.draw_sample(sample_size=50, min_age=60)  # every 60+ sale in window -> includes scripted calls
    camp = asyncio.run(tools.start_campaign(sample["sample_id"], "60+ week 47"))
    assert "error" not in camp, camp
    st = _wait_done(camp["campaign_id"], sample["sample_size"])
    assert st["outcomes"]["POSSIBLE_DISPUTE"] == 3 and st["outcomes"]["UNREACHED"] == 1

    flags = tools.list_flags(campaign_id=camp["campaign_id"])
    by_policy = {c["policy_id"]: c for c in flags["cases"]}
    assert flags["cases"][0]["dispute_confirmed"] is True  # confirmed disputes sorted first
    confirmed, unconfirmed = by_policy["POL-26005"], by_policy["POL-26014"]
    assert confirmed["rm_id"] == "RM-1101" and not unconfirmed["dispute_confirmed"]

    cid = confirmed["case_id"]
    assert "error" in tools.open_case(cid, officer_id="RM-1101")  # sales staff / the selling RM
    assert "error" in tools.open_case(cid, officer_id="OFF-401")  # not authorised to decide
    assert "error" in tools.open_case(cid, officer_id="OFF-999")  # unknown officer
    assert "error" in tools.approve_case(cid, "refund_review", officer_id="OFF-301")  # must open first
    ev = tools.open_case(cid, officer_id="OFF-301")
    assert ev["call"]["quotes"] and ev["call"]["post_call_check"]["agrees"] is True
    assert "error" in tools.open_case(cid, officer_id="OFF-302")  # someone else is reviewing
    assert "error" in tools.approve_case(cid, "approve_everything", officer_id="OFF-301")
    done = tools.approve_case(cid, "refund_review", note="Customer told FD-like guaranteed return",
                              officer_id="OFF-301")
    assert done["status"] == "decided" and done["approver"] == "OFF-301"
    assert "error" in tools.approve_case(cid, "no_action", officer_id="OFF-301")  # no second decision

    ucid = unconfirmed["case_id"]
    tools.open_case(ucid, officer_id="OFF-302")
    assert "error" in tools.approve_case(ucid, "refund_review", officer_id="OFF-302")  # checks disagree, no note
    assert tools.approve_case(ucid, "re_explain_call", officer_id="OFF-302")["decision"] == "re_explain_call"

    pack = tools.audit_pack(cid)
    data = json.loads(pathlib.Path(pack["json"]).read_text(encoding="utf-8"))
    assert data["case"]["approver"] == "OFF-301" and data["sample"]["seed"] == sample["seed"]
    assert [e["action"] for e in data["audit_trail"]] == ["open_case", "open_case", "decide_case"]
    assert pathlib.Path(pack["pdf"]).read_bytes()[:4] == b"%PDF"

    rms = tools.rm_pattern("rm")["rows"]
    assert rms[0]["rm"] == "RM-1101" and rms[0]["coaching_signal"]

    rep = tools.draft_report("2026-06-01", dt.date.today().isoformat())  # campaign is created today
    assert rep["called"] == sample["sample_size"]
    assert rep["decisions"] == {"refund_review": 1, "re_explain_call": 1}
    text = pathlib.Path(rep["path"]).read_text(encoding="utf-8")
    assert "RBI para 85Y" in text and "RM-1101" in text


def test_push_rejects_bad_token(servers):
    r = httpx.post(os.environ["PUSH_RECEIVER_URL"], json={"task": {}},
                   headers={"X-A2A-Notification-Token": "nope"})
    assert r.status_code == 401


def test_voice_agent_down_marks_campaign_failed(monkeypatch):
    monkeypatch.setenv("VOICE_AGENT_URL", "http://127.0.0.1:9")
    sample = tools.draw_sample(sample_size=3, min_age=60)
    out = asyncio.run(tools.start_campaign(sample["sample_id"], "offline"))
    assert "error" in out and case_store.get_campaign(out["campaign_id"])["status"] == "failed"
