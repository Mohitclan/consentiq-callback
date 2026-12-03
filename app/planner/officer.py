"""Officer review of flagged cases. Deterministic code decides who may decide; the model never approves.

Checks, in order:
  1. identity   – signed-in user (Gemini Enterprise / ADK session user id) maps to an officer record;
                  local dev may name an officer_id instead (CONSENTIQ_STRICT_IDENTITY=1 turns that off)
  2. authority  – officer has can_decide=true
  3. independence – officer is not in sales and is not the RM who sold the policy (RBI para 85Y)
  4. state      – case must be opened for review by the same officer before a decision
  5. evidence   – refund_review needs a confirmed dispute (live capture + post-call check agree),
                  or an explicit override note from the officer
The human confirm turn itself is enforced by ADK (approve_case is a require_confirmation tool).
"""
from __future__ import annotations

import json
from typing import Any

from . import case_store, config
from .contracts import DECISIONS
from .sales_data import by_policy


class OfficerError(PermissionError):
    pass


def officers() -> list[dict[str, Any]]:
    return json.loads(config.officers_path().read_text(encoding="utf-8"))["officers"]


def resolve_officer(session_user: str | None, officer_id: str | None) -> dict[str, Any]:
    roster = officers()
    if session_user:
        for o in roster:
            if o.get("login", "").lower() == session_user.lower():
                if officer_id and officer_id != o["officer_id"]:
                    raise OfficerError(f"signed-in user is {o['officer_id']}, not {officer_id}")
                return o
    if officer_id and config.allow_dev_officer_id():
        for o in roster:
            if o["officer_id"] == officer_id:
                return o
        raise OfficerError(f"unknown officer_id {officer_id}")
    raise OfficerError("could not verify officer identity: sign in with an officer account"
                       + ("" if config.allow_dev_officer_id() else " (strict identity mode)")
                       + (" or give your officer_id" if config.allow_dev_officer_id() else ""))


def _check_can_decide(officer: dict[str, Any], case: dict[str, Any]) -> None:
    if officer.get("team") == "sales":
        raise OfficerError("sales staff cannot review call-back cases (independence from sales)")
    if officer["officer_id"] == case.get("rm_id"):
        raise OfficerError("the selling RM cannot review their own case")
    if not officer.get("can_decide"):
        raise OfficerError(f"{officer['officer_id']} is not authorised to decide cases")


def _require_case(case_id: str) -> dict[str, Any]:
    case = case_store.get_case(case_id)
    if not case:
        raise OfficerError(f"no case {case_id}")
    return case


def case_evidence(case: dict[str, Any]) -> dict[str, Any]:
    call = case_store.get_call_result(case["campaign_id"], case["policy_id"]) or {}
    sale = by_policy().get(case["policy_id"], {})
    payload = call.get("payload") or {}
    return {
        "case": case,
        "policy": {k: sale.get(k) for k in ("policy_id", "customer_name", "age", "product_type", "product_name",
                                             "premium_inr", "sale_date", "rm_id", "branch_id", "branch_name")},
        "call": {k: payload.get(k) for k in ("outcome", "language", "beliefs", "quotes", "rule_ids",
                                              "post_call_check", "callback_booked", "latency_ms")},
        "allowed_decisions": list(DECISIONS),
    }


def open_case(case_id: str, session_user: str | None, officer_id: str | None) -> dict[str, Any]:
    officer = resolve_officer(session_user, officer_id)
    case = _require_case(case_id)
    _check_can_decide(officer, case)
    if case["status"] == "decided":
        return {"note": "case already decided", **case_evidence(case)}
    if case["status"] == "officer_review" and case.get("reviewer") not in (None, officer["officer_id"]):
        raise OfficerError(f"case is under review by {case['reviewer']}")
    case_store.set_case(case_id, officer["officer_id"], "open_case", status="officer_review",
                        reviewer=officer["officer_id"])
    return {"reviewer": officer["officer_id"], **case_evidence(_require_case(case_id))}


def decide(case_id: str, decision: str, note: str, session_user: str | None, officer_id: str | None) -> dict[str, Any]:
    officer = resolve_officer(session_user, officer_id)
    case = _require_case(case_id)
    _check_can_decide(officer, case)
    if decision not in DECISIONS:
        raise OfficerError(f"decision must be one of {DECISIONS}")
    if case["status"] == "decided":
        raise OfficerError(f"case already decided ({case['decision']} by {case['approver']})")
    if case["status"] != "officer_review" or case.get("reviewer") != officer["officer_id"]:
        raise OfficerError("open the case for review first (open_case) – the officer must see the evidence")
    if decision == "refund_review" and not case["dispute_confirmed"] and len((note or "").strip()) < 15:
        raise OfficerError("live capture and post-call check did not both confirm a dispute; "
                           "a refund review needs an override note (>= 15 characters) explaining why")
    case_store.set_case(case_id, officer["officer_id"], "decide_case", status="decided", decision=decision,
                        decision_note=note or "", approver=officer["officer_id"], decided_at=case_store.now())
    return {"decided": True, **_require_case(case_id)}
