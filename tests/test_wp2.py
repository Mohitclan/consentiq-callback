"""WP2: seed data, tools, rules in code, cost per call (no API key needed)."""
import json

from app import tools
from app.planner import config
from app.tools import cost, data, rules
from app.ui.standin_agent import new_call


def test_seed_data_is_consistent():
    sales = data.sales()
    pols = json.loads((data.DATA / "policies.json").read_text())["policies"]
    assert config.sales_path() == data.DATA / "sales.json" and len(sales) == 24
    assert {p["policy_id"] for p in pols} == set(sales)
    for pid in sales:
        f = tools.get_policy_facts(pid)
        assert f["fact_sheet_version"].startswith("FS-") and f["returns"] and f["charges"]


def test_facts_are_policy_level():
    ulip, ann = tools.get_policy_facts("POL-26005"), tools.get_policy_facts("POL-26007")
    assert ulip["guaranteed"] is False and ulip["lock_in_years"] == 5 and ulip["fund"]
    assert ann["guaranteed"] is True and ann["annuity_inr_per_year"] > 0


def test_verify_soft_name_plus_product_or_month_incl_hindi():
    s = data.sales()["POL-26005"]
    first = s["customer_name"].split()[0]
    assert tools.verify_soft("POL-26005", first, "ULIP", "")["verified"]
    assert tools.verify_soft("POL-26005", s["customer_name"], "", "नवंबर")["verified"] == (s["sale_date"][5:7] == "11")
    assert not tools.verify_soft("POL-26005", "Someone Else", "ULIP", "November")["verified"]
    assert not tools.verify_soft("POL-26005", first, "", "")["verified"]  # name alone is not enough


def test_rules_first_capture_and_evidence():
    b = [{"slot": "belief_guaranteed", "value": "true"}, {"slot": "belief_guaranteed", "value": "false"},
         {"slot": "liquidity_need_months", "value": "24"}]
    fired = rules.explain("POL-26005", b)
    assert [f["rule_id"] for f in fired] == ["BELIEF_GUARANTEED", "NEED_LT_LOCKIN"]
    assert fired[0]["evidence"]["fact_sheet_version"].startswith("FS-ULIP")
    assert rules.evaluate_rules("POL-26007", [{"slot": "belief_guaranteed", "value": "haan"}]) == []  # annuity
    assert rules.evaluate_rules("POL-26020", []) == ["AGE_OUT_OF_BAND"]  # 83-year-old sold a ULIP


def test_callstate_uses_wp2_tools(tmp_path):
    c = new_call("POL-26005")
    out = c.call_tool("book_callback", {"reason": "asked for a person"})
    assert out["callback_id"].startswith("CB-POL-26005") and c.callback_booked
    assert (config.out_dir() / "callbacks.jsonl").exists()
    assert c.call_tool("get_policy_facts", {})["fact_sheet_version"] == "FS-ULIP-SW-2026.2"
    assert tools.record_belief("liquidity_need_months", "soon")["ok"] is False


def test_free_look_uses_pinned_today(monkeypatch):
    monkeypatch.setenv("CONSENTIQ_TODAY", "2026-11-28")
    s = data.sales()["POL-26005"]
    import datetime as dt
    left = 30 - (dt.date(2026, 11, 28) - dt.date.fromisoformat(s["sale_date"])).days
    assert tools.free_look_status("POL-26005") == {"applies": left > 0, "days_left": max(left, 0), "free_look_days": 30}
    assert tools.free_look_status("POL-26009")["applies"] is False  # mutual fund


def test_cost_report_excludes_mock_and_flags_unverified():
    pr = cost.load_pricing()
    calls = [{"policy_id": "A", "outcome": "CONFIRMED", "mock": False, "backend": "adk_live", "tokens_in": 20000,
              "tokens_out": 6000, "duration_s": 180, "post_call_check": {"tokens_in": 2000, "tokens_out": 200}},
             {"policy_id": "B", "outcome": "CONFIRMED", "mock": True, "backend": "mock", "tokens_in": 9999,
              "tokens_out": 9999, "duration_s": 60}]
    text, s = cost.report(calls, pr)
    usd = (18000 * 3 + 5800 * 12 + 2000 * 0.30 + 200 * 2.5) / 1e6
    assert s["priced_calls"] == 1 and s["ai_inr_median"] == round(usd * pr["usd_inr"], 2)
    assert ("UNVERIFIED" in text) == (not pr["verified"]) and "(MOCK)" in text


def test_free_text_guaranteed_belief_still_flags():
    from app.tools import rules
    for v, want in [("true", True), ("8% guaranteed returns", True), ("FD jaisa, fixed 8%", True),
                    ("market-linked, not guaranteed", False), ("guarantee nahi hai", False), ("false", False)]:
        assert rules.believes_guaranteed(v) is want, v
    fired = rules.evaluate_rules("POL-26005", [{"slot": "belief_guaranteed", "value": "8% guaranteed returns"},
                                               {"slot": "belief_guaranteed", "value": "market-linked, not guaranteed"}])
    assert "BELIEF_GUARANTEED" in fired
