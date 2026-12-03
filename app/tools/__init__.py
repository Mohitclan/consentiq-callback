"""WP2 – data, tools and rules for the ConsentIQ voice agent (signatures from docs/team/WORK_SPLIT.md §1).

    get_policy_facts(policy_id)                                -> facts from policy record + versioned fact sheet
    verify_soft(policy_id, name, product, purchase_month)      -> {verified}   (no codes, ever)
    record_belief(slot, value, verbatim_quote)                 -> {ok}         (validates + normalises)
    free_look_status(policy_id)                                -> {applies, days_left}
    book_callback(policy_id, reason)                           -> {slot_time, callback_id}
    evaluate_rules(policy_id, beliefs)                         -> [rule_id]    (rules in code, app/tools/rules.py)
The call state machine (app/ui/standin_agent.CallState) uses these automatically when this package exists.
Cost per call: python -m app.tools.cost <calls.jsonl | var/calls>. Post-call Flash pass: app/voice/post_call.py.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
from typing import Any

from . import data
from .rules import RULES, evaluate_rules, explain  # noqa: F401

BELIEF_SLOTS = ("belief_guaranteed", "liquidity_need_months", "understood_lockin", "understood_charges")
MONTHS_HI = {"जनवरी": 1, "फ़रवरी": 2, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7,
             "अगस्त": 8, "सितंबर": 9, "सितम्बर": 9, "अक्टूबर": 10, "नवंबर": 11, "नवम्बर": 11, "दिसंबर": 12,
             "दिसम्बर": 12}
PRODUCT_WORDS = {
    "ULIP": ("ulip", "unit linked", "unit-linked", "यूलिप", "insurance", "bima", "बीमा", "wealth"),
    "ANNUITY": ("annuity", "pension", "पेंशन", "एन्युटी", "jeevan", "जीवन", "income"),
    "MUTUAL_FUND": ("mutual", "fund", "म्यूचुअल", "फंड", "sip", "balanced"),
}


def _norm(s: str | None) -> str:
    return unicodedata.normalize("NFC", (s or "")).strip().lower()


def get_policy_facts(policy_id: str) -> dict[str, Any]:
    rec = data.policy(policy_id)
    fs = data.fact_sheet(data.code_for(rec))
    out = {"product": rec["product_name"], "product_type": rec["product_type"], "annuitant": rec["customer_name"],
           "premium": rec["premium_inr"], "term_years": rec.get("term_years", fs["term_years"]),
           "lock_in_years": fs["lock_in_years"], "guaranteed": fs["guaranteed"], "returns": fs["returns"],
           "lockin": fs["lockin"], "charges": fs["charges"], "surrender": fs["surrender"],
           "free_look_days": fs["free_look_days"], "fact_sheet_version": fs["version"],
           "purchase_date": rec["sale_date"], "source": "policy record + verified fact sheet (SYNTHETIC)"}
    for k in ("fund", "premium_mode", "sum_assured_inr", "annuity_inr_per_year", "annuity_frequency",
              "annuity_option", "investment_mode"):
        if k in rec:
            out[k] = rec[k]
    return out


def _month_of(text: str) -> int | None:
    t = _norm(text)
    for i in range(1, 13):
        name = dt.date(2026, i, 1).strftime("%B").lower()
        if name[:3] in t:
            return i
    for hi, i in MONTHS_HI.items():
        if hi in t:
            return i
    m = re.search(r"\b(1[0-2]|0?[1-9])\b", t)
    return int(m.group(1)) if m else None


def verify_soft(policy_id: str, name: str = "", product: str = "", purchase_month: str = "") -> dict[str, Any]:
    """Name must match, plus product OR purchase month. Never asks for or accepts codes/OTP/PAN."""
    rec = data.policy(policy_id)
    parts = [p for p in _norm(rec["customer_name"]).split() if len(p) > 1]
    said = _norm(name)
    ok_name = bool(parts) and parts[0] in said
    ok_prod = any(w in _norm(product) for w in PRODUCT_WORDS[rec["product_type"]]) or \
        _norm(rec["product_name"].split()[0]) in _norm(product)
    ok_month = purchase_month and _month_of(purchase_month) == dt.date.fromisoformat(rec["sale_date"]).month
    return {"verified": bool(ok_name and (ok_prod or ok_month)), "matched": {
        "name": ok_name, "product": bool(ok_prod), "purchase_month": bool(ok_month)}}


def record_belief(slot: str, value: Any, verbatim_quote: str = "") -> dict[str, Any]:
    if slot not in BELIEF_SLOTS:
        return {"ok": False, "error": f"slot must be one of {BELIEF_SLOTS}"}
    if slot == "liquidity_need_months":
        try:
            float(value)
        except (TypeError, ValueError):
            return {"ok": False, "error": "liquidity_need_months must be a number of months"}
    return {"ok": True, "slot": slot, "quoted": bool(verbatim_quote)}


def free_look_status(policy_id: str) -> dict[str, Any]:
    rec = data.policy(policy_id)
    days = data.fact_sheet(data.code_for(rec))["free_look_days"]
    if not days:
        return {"applies": False, "days_left": 0}
    left = days - (data.today() - dt.date.fromisoformat(rec["sale_date"])).days
    return {"applies": left > 0, "days_left": max(left, 0), "free_look_days": days}


def _next_working_day(d: dt.date) -> dt.date:
    d += dt.timedelta(days=1)
    while d.weekday() == 6:  # Sunday
        d += dt.timedelta(days=1)
    return d


def book_callback(policy_id: str, reason: str = "") -> dict[str, Any]:
    from app.planner import config

    day = _next_working_day(data.today())
    cb = {"callback_id": f"CB-{policy_id}-{day:%m%d}", "policy_id": policy_id, "reason": reason[:300],
          "slot_time": f"{day:%a %d %b}, 11:00–13:00 (officer, independent of sales)", "booked_on": str(data.today())}
    out = config.out_dir()
    out.mkdir(parents=True, exist_ok=True)
    with (out / "callbacks.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(cb, ensure_ascii=False) + "\n")
    return {"slot_time": cb["slot_time"], "callback_id": cb["callback_id"]}
