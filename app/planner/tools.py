"""ADK tool functions for the Callback Planner. Thin wrappers: all logic is deterministic code in sibling modules.

Every tool returns a dict; failures come back as {"error": "..."} so the model can explain them.
"""
from __future__ import annotations

import datetime as dt
import os
from collections import Counter
from typing import Any, Optional

from google.adk.tools import ToolContext

from . import a2a_client, case_store, config, officer, reporting, sampling, sales_data


def today() -> dt.date:
    """CONSENTIQ_TODAY=yyyy-mm-dd pins 'today' for repeatable demos."""
    return dt.date.fromisoformat(os.environ["CONSENTIQ_TODAY"]) if os.environ.get("CONSENTIQ_TODAY") else dt.date.today()


def _user(tool_context: Optional[ToolContext]) -> str:
    try:
        return tool_context.user_id if tool_context else "local"
    except Exception:  # noqa: BLE001 – context without a session
        return "local"


def _age_band(age: int) -> str:
    return "80+" if age >= 80 else "70-79" if age >= 70 else "60-69" if age >= 60 else "<60"


def query_sales(product_type: str = "", sold_from: str = "", sold_to: str = "", min_age: int = 0,
                branch_id: str = "", rm_id: str = "") -> dict[str, Any]:
    """Look up financial products sold, to plan a callback campaign.

    Args:
        product_type: ULIP, ANNUITY or MUTUAL_FUND; empty for all.
        sold_from: first sale date, yyyy-mm-dd (inclusive); empty for no limit.
        sold_to: last sale date, yyyy-mm-dd (inclusive); empty for no limit.
        min_age: only customers at least this old; 0 for all.
        branch_id: optional branch filter, e.g. BR-DEL-04.
        rm_id: optional relationship-manager filter, e.g. RM-1101.
    """
    try:
        rows = sales_data.filter_sales(product_type or None, sold_from or None, sold_to or None,
                                       min_age or None, branch_id or None, rm_id or None)
    except ValueError as e:
        return {"error": str(e)}
    t = today()
    return {
        "today": t.isoformat(),
        "count": len(rows),
        "by_product": dict(Counter(r["product_type"] for r in rows)),
        "by_age_band": dict(Counter(_age_band(r["age"]) for r in rows)),
        "outside_30_day_window": sum(not sales_data.within_30_days(r["sale_date"], t) for r in rows),
        "rows": [{k: r[k] for k in ("policy_id", "age", "product_type", "premium_inr", "sale_date", "rm_id",
                                    "branch_id")} for r in rows[:50]],
    }


def draw_sample(sample_size: int, product_type: str = "", sold_from: str = "", sold_to: str = "",
                min_age: int = 0, seed: int = 0) -> dict[str, Any]:
    """Draw a seeded, risk-weighted, reproducible sample of sales to call back. Logged for audit.

    Only sales still inside the RBI 30-day feedback window are eligible.

    Args:
        sample_size: how many customers to call.
        product_type: ULIP, ANNUITY or MUTUAL_FUND; empty for all.
        sold_from: first sale date yyyy-mm-dd; empty for no limit.
        sold_to: last sale date yyyy-mm-dd; empty for no limit.
        min_age: only customers at least this old (e.g. 60); 0 for all.
        seed: random seed; 0 = derive from today's date (recorded either way).
    """
    try:
        rows = sales_data.filter_sales(product_type or None, sold_from or None, sold_to or None, min_age or None)
    except ValueError as e:
        return {"error": str(e)}
    t = today()
    eligible = [r for r in rows if sales_data.within_30_days(r["sale_date"], t)]
    if not eligible:
        return {"error": "no sales in the 30-day feedback window match these filters", "matched": len(rows)}
    seed = seed or int(t.strftime("%Y%m%d"))
    rm_rates = case_store.rm_flag_rates()
    chosen, weights = sampling.draw(eligible, sample_size, seed, rm_rates)
    filters = {"product_type": product_type or None, "sold_from": sold_from or None, "sold_to": sold_to or None,
               "min_age": min_age or None, "today": t.isoformat()}
    sample_id = case_store.save_sample(filters, seed, len(eligible), weights, [r["policy_id"] for r in chosen])
    return {
        "sample_id": sample_id, "seed": seed, "population": len(eligible),
        "excluded_outside_30_days": len(rows) - len(eligible), "sample_size": len(chosen),
        "selected": [{"policy_id": r["policy_id"], "age": r["age"], "product_type": r["product_type"],
                      "rm_id": r["rm_id"], "weight": weights[r["policy_id"]],
                      "why": sampling.risk_weight(r, rm_rates)[1]} for r in chosen],
    }


async def start_campaign(sample_id: str, name: str, tool_context: ToolContext = None) -> dict[str, Any]:
    """Start a callback campaign: send the sample to the Callback Voice Agent over A2A.

    Results arrive per call via push notifications; check with campaign_status.

    Args:
        sample_id: id returned by draw_sample (e.g. SMP-1A2B3C4D).
        name: short campaign name, e.g. "ULIP 60+ week 47".
    """
    sample = case_store.get_sample(sample_id)
    if not sample:
        return {"error": f"no sample {sample_id}; call draw_sample first"}
    url = config.voice_agent_url()
    c = case_store.create_campaign(sample_id, name, _user(tool_context), url)
    try:
        sent = await a2a_client.send_campaign(url, c["campaign_id"], sample["selected"], config.push_receiver_url(),
                                              c["push_token"])
    except Exception as e:  # noqa: BLE001 – report any transport failure to the analyst
        case_store.update_campaign(c["campaign_id"], status="failed", error=str(e)[:500])
        return {"error": f"could not reach voice agent at {url}: {e}", "campaign_id": c["campaign_id"]}
    case_store.update_campaign(c["campaign_id"], status="submitted", a2a_task_id=sent["task_id"])
    return {"campaign_id": c["campaign_id"], "a2a_task_id": sent["task_id"], "voice_agent": sent["agent_name"],
            "customers": len(sample["selected"]), "status": "submitted"}


async def campaign_status(campaign_id: str) -> dict[str, Any]:
    """Progress of a campaign: calls finished, outcomes, cases opened. Pulls from the voice agent if pushes lag.

    Args:
        campaign_id: id returned by start_campaign (e.g. CMP-1A2B3C4D).
    """
    camp = case_store.get_campaign(campaign_id)
    if not camp:
        return {"error": f"no campaign {campaign_id}"}
    sample = case_store.get_sample(camp["sample_id"]) or {"selected": []}
    results = case_store.call_results(campaign_id)
    pulled = None
    if camp.get("a2a_task_id") and len(results) < len(sample["selected"]) and camp["status"] not in ("failed",):
        try:
            task = await a2a_client.fetch_task(camp["voice_agent_url"], camp["a2a_task_id"])
            from .push_receiver import TERMINAL, ingest_results
            pulled = ingest_results(campaign_id, task["results"])["stored"]
            if task["state"] in TERMINAL:
                case_store.update_campaign(campaign_id, status=TERMINAL[task["state"]], completed_at=case_store.now())
            camp = case_store.get_campaign(campaign_id)
            results = case_store.call_results(campaign_id)
        except Exception as e:  # noqa: BLE001
            pulled = f"pull failed: {e}"
    cases = case_store.list_cases(campaign_id=campaign_id)
    return {"campaign_id": campaign_id, "name": camp["name"], "status": camp["status"],
            "planned": len(sample["selected"]), "finished": len(results),
            "outcomes": dict(Counter(r["outcome"] for r in results)), "cases_opened": len(cases),
            "pulled_from_voice_agent": pulled}


def list_flags(campaign_id: str = "", status: str = "") -> dict[str, Any]:
    """List cases that need an officer, most urgent first (confirmed disputes first).

    Args:
        campaign_id: optional campaign filter.
        status: flagged, officer_review or decided; empty for all.
    """
    cases = case_store.list_cases(campaign_id or None, status or None)
    return {"count": len(cases), "cases": [
        {k: c[k] for k in ("case_id", "policy_id", "outcome", "rule_ids", "quotes", "dispute_confirmed", "priority",
                           "status", "rm_id", "branch_id", "decision")} for c in cases]}


def open_case(case_id: str, officer_id: str = "", tool_context: ToolContext = None) -> dict[str, Any]:
    """Officer opens a flagged case for review and sees the evidence (quotes, rules, policy facts, checks).

    Identity is the signed-in user; in local dev the officer may give their officer_id.

    Args:
        case_id: e.g. CASE-1A2B3C4D.
        officer_id: e.g. OFF-301 (local dev only; ignored when the signed-in user is a known officer).
    """
    try:
        return officer.open_case(case_id, _user(tool_context), officer_id or None)
    except officer.OfficerError as e:
        return {"error": str(e)}


def approve_case(case_id: str, decision: str, note: str = "", officer_id: str = "",
                 tool_context: ToolContext = None) -> dict[str, Any]:
    """Record the officer's decision on a case they opened. Requires the officer's explicit confirmation.

    Args:
        case_id: e.g. CASE-1A2B3C4D.
        decision: refund_review, re_explain_call or no_action.
        note: officer's reason; required (>= 15 chars) for refund_review when the dispute is not confirmed.
        officer_id: e.g. OFF-301 (local dev only).
    """
    case = case_store.get_case(case_id)
    if decision == "refund_review" and case and not case["dispute_confirmed"] and tool_context is not None:
        # An override must carry the OFFICER's reason. The model must not write it, so the note has to appear
        # in something the user actually typed in this session (checked in code, not by instruction).
        if not _typed_by_user(tool_context, note):
            return {"error": "Overriding the checks needs the officer's own reason. Ask the officer to type why "
                             "a refund review is needed, then pass their words unchanged as the note."}
    try:
        return officer.decide(case_id, decision, note, _user(tool_context), officer_id or None)
    except officer.OfficerError as e:
        return {"error": str(e)}


def _norm(s: str) -> str:
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in s).split())


def _typed_by_user(tool_context: ToolContext, note: str) -> bool:
    want = _norm(note or "")
    if len(want) < 15:
        return False
    try:
        events = tool_context.session.events
    except Exception:  # noqa: BLE001
        return False
    for ev in events:
        if getattr(ev, "author", None) != "user" or not ev.content:
            continue
        typed = _norm(" ".join(p.text for p in ev.content.parts or [] if getattr(p, "text", None)))
        if want in typed:
            return True
    return False


def rm_pattern(group_by: str = "rm") -> dict[str, Any]:
    """Flag rates by relationship manager or branch, for coaching signals.

    Args:
        group_by: "rm" or "branch".
    """
    try:
        return {"group_by": group_by, "rows": reporting.rm_pattern(group_by)}
    except ValueError as e:
        return {"error": str(e)}


def draft_report(period_start: str, period_end: str) -> dict[str, Any]:
    """Draft the half-yearly RBI para 85Y feedback report (Markdown file) for compliance sign-off.

    Args:
        period_start: yyyy-mm-dd.
        period_end: yyyy-mm-dd.
    """
    try:
        return reporting.draft_report(period_start, period_end)
    except ValueError as e:
        return {"error": str(e)}


def audit_pack(case_id: str) -> dict[str, Any]:
    """Write the audit pack (JSON + PDF) for one case: policy, quotes, rules, checks, decision, sampling, trail.

    Args:
        case_id: e.g. CASE-1A2B3C4D.
    """
    try:
        return reporting.audit_pack(case_id)
    except ValueError as e:
        return {"error": str(e)}
