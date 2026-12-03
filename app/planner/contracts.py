"""Shared contracts from docs/team/WORK_SPLIT.md section 1 (WP1 voice agent <-> WP3 planner, WP2 case records).

Keep this file in sync with the work-split doc; it is the single place the planner validates incoming data.
"""
from __future__ import annotations

from typing import Any

OUTCOMES = ("CONFIRMED", "CONFUSED", "POSSIBLE_DISPUTE", "HUMAN_REVIEW", "REFUSED", "UNREACHED")
# Outcomes that open a case for an officer. CONFUSED = teach-back failed, needs a re-explanation call.
FLAG_OUTCOMES = ("POSSIBLE_DISPUTE", "HUMAN_REVIEW", "CONFUSED")
CASE_STATUSES = ("flagged", "officer_review", "decided")
DECISIONS = ("refund_review", "re_explain_call", "no_action")

# Campaign task the planner sends over A2A: {campaign_id, policy_ids[]}
# Per-call artifact the voice agent returns (no phone numbers, no audio):
CALL_RESULT_REQUIRED = ("policy_id", "outcome")
CALL_RESULT_FIELDS = (
    "policy_id", "outcome", "beliefs", "quotes", "rule_ids", "latency_ms", "tokens_in", "tokens_out",
)
# Optional extras the planner understands if WP1/WP2 send them.
CALL_RESULT_OPTIONAL = ("post_call_check", "language", "callback_booked", "duration_s")
FORBIDDEN_KEYS = ("phone", "phone_number", "mobile", "audio", "audio_b64", "recording_url")


class ContractError(ValueError):
    pass


def _as_int(v: Any) -> Any:
    # A2A data parts travel as protobuf Values, so integers arrive as floats (4326 -> 4326.0).
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def normalise_call_result(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate one per-call artifact and return a clean copy (raises ContractError)."""
    if not isinstance(raw, dict):
        raise ContractError("call result must be an object")
    for key in CALL_RESULT_REQUIRED:
        if not raw.get(key):
            raise ContractError(f"call result missing '{key}'")
    bad = [k for k in raw if k.lower() in FORBIDDEN_KEYS]
    if bad:
        raise ContractError(f"call result must not contain {bad} (no phone numbers / audio over A2A)")
    if raw["outcome"] not in OUTCOMES:
        raise ContractError(f"unknown outcome {raw['outcome']!r}; expected one of {OUTCOMES}")
    out = {
        "policy_id": str(raw["policy_id"]),
        "outcome": raw["outcome"],
        "beliefs": list(raw.get("beliefs") or []),
        "quotes": [str(q) for q in (raw.get("quotes") or [])],
        "rule_ids": [str(r) for r in (raw.get("rule_ids") or [])],
        "latency_ms": [_as_int(x) for x in (raw.get("latency_ms") or [])],
        "tokens_in": _as_int(raw.get("tokens_in") or 0),
        "tokens_out": _as_int(raw.get("tokens_out") or 0),
    }
    for key in CALL_RESULT_OPTIONAL:
        if key in raw:
            out[key] = _as_int(raw[key]) if not isinstance(raw[key], (dict, list)) else raw[key]
    return out


def dispute_confirmed(result: dict[str, Any]) -> bool:
    """A dispute counts only when the live capture AND the post-call Gemini Flash pass agree."""
    check = result.get("post_call_check") or {}
    return result.get("outcome") == "POSSIBLE_DISPUTE" and bool(check.get("agrees"))
