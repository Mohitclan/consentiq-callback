"""Rules in code (WP2). The model only captures beliefs; these functions decide which rules fire.

BELIEF_GUARANTEED  customer FIRST said returns are guaranteed, but the fact sheet says they are not
NEED_LT_LOCKIN     customer needs the money sooner than the lock-in ends
AGE_OUT_OF_BAND    customer's age is outside the product's eligible/suitability band on the fact sheet
The first capture of a slot is the evidence (what they were told), even if a later teach-back corrects it.
"""
from __future__ import annotations

from typing import Any

from . import data

TRUE_WORDS = {"true", "yes", "haan", "ha", "1", "y", "हाँ", "हां"}
RULES = {
    "BELIEF_GUARANTEED": "Customer believed returns were guaranteed; fact sheet says they are not.",
    "NEED_LT_LOCKIN": "Customer needs the money before the lock-in ends.",
    "AGE_OUT_OF_BAND": "Customer's age is outside the product's eligible band.",
}
DISPUTE_RULES = ("BELIEF_GUARANTEED", "NEED_LT_LOCKIN")


def truthy(v: Any) -> bool:
    return str(v).strip().lower() in TRUE_WORDS


_NEG = ("not guarantee", "no guarantee", "non-guarantee", "non guarantee", "nahi", "नहीं", "market", "false", "not fixed",
        "no fixed", "variable", "uncertain", "may fall")
_POS = ("guarantee", "गारंट", "gaurant", "assured", "fixed return", "fixed 8", "like fd", "like an fd", "fd jaisa",
        "fd जैसा", "एफडी", "safe", "no risk")


def believes_guaranteed(v: Any) -> bool:
    """The model may write 'true' or a phrase ('8% guaranteed returns', 'FD jaisa'). Negations win; unknown -> False."""
    t = str(v).strip().lower()
    if truthy(t):
        return True
    if any(n in t for n in _NEG):
        return False
    return any(w in t for w in _POS)


def first(beliefs: list[dict[str, Any]], slot: str) -> Any:
    vals = [b.get("value") for b in beliefs if b.get("slot") == slot]
    return vals[0] if vals else None


def explain(policy_id: str, beliefs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fired rules with the evidence used (for the case record / audit pack)."""
    rec = data.policy(policy_id)
    fs = data.fact_sheet(data.code_for(rec))
    fired = []
    g = first(beliefs, "belief_guaranteed")
    if g is not None and believes_guaranteed(g) and not fs["guaranteed"]:
        fired.append({"rule_id": "BELIEF_GUARANTEED", "evidence": {"belief_guaranteed": str(g),
                      "fact_sheet_guaranteed": False, "fact_sheet_version": fs["version"]}})
    need, lock = first(beliefs, "liquidity_need_months"), fs.get("lock_in_years")
    try:
        if need is not None and lock and float(need) < lock * 12:
            fired.append({"rule_id": "NEED_LT_LOCKIN", "evidence": {"liquidity_need_months": float(need),
                          "lock_in_months": lock * 12, "fact_sheet_version": fs["version"]}})
    except (TypeError, ValueError):
        pass
    band, age = fs.get("eligible_age") or {}, rec.get("age")
    if age is not None and ((band.get("min") is not None and age < band["min"]) or
                            (band.get("max") is not None and age > band["max"])):
        fired.append({"rule_id": "AGE_OUT_OF_BAND", "evidence": {"age": age, "eligible_age": band,
                      "fact_sheet_version": fs["version"]}})
    for f in fired:
        f["description"] = RULES[f["rule_id"]]
    return fired


def evaluate_rules(policy_id: str, beliefs: list[dict[str, Any]]) -> list[str]:
    return [f["rule_id"] for f in explain(policy_id, beliefs)]
