"""STAND-IN call logic so the UI, simulator and eval can run before WP1 (voice agent) and WP2 (tools/rules) land.

Everything here is a placeholder with the shapes from docs/team/WORK_SPLIT.md §1:
  * tools: get_policy_facts, verify_soft, record_belief, free_look_status, book_callback (+ end_call)
  * rules: BELIEF_GUARANTEED, NEED_LT_LOCKIN, AGE_OUT_OF_BAND
  * outcome codes: CONFIRMED, CONFUSED, POSSIBLE_DISPUTE, HUMAN_REVIEW, REFUSED, UNREACHED
Raj's WP2 package `app/tools` (data, tools, rules) is now in the repo, so its functions are used (see `_wp2()`);
the placeholders below only run if app.tools is removed.
Product facts are SYNTHETIC (fact sheet "v0-standin"); never present them as a real bank's terms.
"""
from __future__ import annotations

import datetime as dt
import importlib
from dataclasses import dataclass, field
from typing import Any

from app.planner.sales_data import by_policy

FACT_SHEET_VERSION = "v0-standin"
PRODUCT_FACTS = {
    "ULIP": {"guaranteed": False, "lock_in_years": 5, "term_years": 10, "free_look_days": 30,
             "returns": "Returns are market-linked and NOT guaranteed.",
             "lockin": "Money is locked in for 5 years; no withdrawal before that.",
             "charges": "Premium allocation, policy admin, mortality and fund management charges are deducted."},
    "ANNUITY": {"guaranteed": True, "lock_in_years": None, "term_years": None, "free_look_days": 30,
                "returns": "The pension amount is fixed at purchase for life.",
                "lockin": "The purchase price is not paid back as a lump sum; it buys a lifelong pension.",
                "charges": "Charges are built into the annuity rate; there is no separate fee."},
    "MUTUAL_FUND": {"guaranteed": False, "lock_in_years": 0, "term_years": None, "free_look_days": None,
                    "returns": "Returns depend on the market and are NOT guaranteed.",
                    "lockin": "No lock-in; units can be redeemed, an exit load may apply in year one.",
                    "charges": "An expense ratio is charged every year."},
}
CALLBACK_REASONS = ("customer_request", "belief_mismatch", "identity_failed")
BELIEF_SLOTS = ("belief_guaranteed", "liquidity_need_months", "understood_lockin", "understood_charges")
TRUE_WORDS = {"true", "yes", "haan", "1", "y"}


def _wp2(name: str):
    """Use Raj's WP2 implementation when it exists (app.tools.<name>), else None."""
    try:
        mod = importlib.import_module("app.tools")
        return getattr(mod, name, None)
    except ImportError:
        return None


def _believes_guaranteed(v: Any) -> bool:
    try:
        from app.tools.rules import believes_guaranteed
        return believes_guaranteed(v)
    except Exception:
        return _truthy(v)


def _truthy(v: Any) -> bool:
    return str(v).strip().lower() in TRUE_WORDS


@dataclass
class CallState:
    policy_id: str
    sale: dict[str, Any]
    beliefs: list[dict[str, Any]] = field(default_factory=list)
    quotes: list[str] = field(default_factory=list)
    verified: bool | None = None
    callback_booked: bool = False
    ended: str | None = None  # completed | refused | wrong_person | hung_up
    callback_code: str | None = None  # customer_request | belief_mismatch | identity_failed
    _free_look_asked: bool = False
    tools_called: list[str] = field(default_factory=list)

    # ---------------- tools (WORK_SPLIT signatures) ----------------
    def get_policy_facts(self, policy_id: str | None = None) -> dict[str, Any]:
        if (fn := _wp2("get_policy_facts")):
            return fn(self.policy_id)
        f = PRODUCT_FACTS[self.sale["product_type"]]
        return {"product": self.sale["product_name"], "product_type": self.sale["product_type"],
                "annuitant": self.sale["customer_name"], "premium": self.sale["premium_inr"],
                "term_years": f["term_years"], "lock_in_years": f["lock_in_years"], "guaranteed": f["guaranteed"],
                "returns": f["returns"], "lockin": f["lockin"], "charges": f["charges"],
                "fact_sheet_version": FACT_SHEET_VERSION}

    def verify_soft(self, name: str = "", product: str = "", purchase_month: str = "",
                    policy_id: str | None = None) -> dict[str, Any]:
        if (fn := _wp2("verify_soft")):
            out = fn(self.policy_id, name, product, purchase_month)
        else:
            first = self.sale["customer_name"].split()[0].lower()
            month = dt.date.fromisoformat(self.sale["sale_date"]).strftime("%B").lower()
            ok_name = first in (name or "").lower()
            ok_prod = any(w in (product or "").lower() for w in
                          (self.sale["product_type"].lower().replace("_", " "), "ulip", "annuity", "pension",
                           "mutual", "fund", "insurance", "bima", self.sale["product_name"].split()[0].lower()))
            ok_month = month[:3] in (purchase_month or "").lower() or str(
                dt.date.fromisoformat(self.sale["sale_date"]).month) == str(purchase_month).strip()
            out = {"verified": ok_name and (ok_prod or ok_month)}
        self.verified = bool(out.get("verified"))
        return out

    def record_belief(self, slot: str, value: Any, verbatim_quote: str = "") -> dict[str, Any]:
        if slot not in BELIEF_SLOTS:
            return {"ok": False, "error": f"slot must be one of {BELIEF_SLOTS}"}
        if (fn := _wp2("record_belief")):
            fn(slot, value, verbatim_quote)
        self.beliefs.append({"slot": slot, "value": str(value)})
        if verbatim_quote:
            self.quotes.append(verbatim_quote)
        return {"ok": True}

    def free_look_status(self, policy_id: str | None = None, today: dt.date | None = None) -> dict[str, Any]:
        if (fn := _wp2("free_look_status")):
            return fn(self.policy_id)
        days = PRODUCT_FACTS[self.sale["product_type"]]["free_look_days"]
        if not days:
            return {"applies": False, "days_left": 0}
        today = today or dt.date.today()
        left = days - (today - dt.date.fromisoformat(self.sale["sale_date"])).days
        return {"applies": left > 0, "days_left": max(left, 0)}

    def callback_reason(self, said: str = "") -> str:
        """Audit-safe reason code: the model may only pick from CALLBACK_REASONS; anything else is derived from
        the evidence in code (never a model-written sentence in the audit trail)."""
        if said in CALLBACK_REASONS:
            return said
        if self.verified is False:
            return "identity_failed"
        if self.rule_ids():
            return "belief_mismatch"
        return "customer_request"

    def book_callback(self, reason: str = "", policy_id: str | None = None) -> dict[str, Any]:
        code = self.callback_reason(str(reason or "").strip())
        if (fn := _wp2("book_callback")):
            out = fn(self.policy_id, code)
        else:
            out = {"slot_time": "next working day, 11:00–13:00 (officer, independent of sales)"}
        self.callback_booked = True
        self.callback_code = code
        return {**out, "reason": code}

    def end_call(self, reason: str = "completed") -> dict[str, Any]:
        reason = reason if reason in ("completed", "refused", "wrong_person") else "completed"
        # A verified customer must hear their free-look days before a completed call ends (asked once).
        if (reason == "completed" and self.verified and "free_look_status" not in self.tools_called
                and not self._free_look_asked):
            self._free_look_asked = True
            return {"ok": False, "error": "Before ending: call free_look_status and tell the customer the days left "
                                          "(if it applies), then call end_call again."}
        self.ended = reason
        return {"ok": True}

    def call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        fn = {"get_policy_facts": self.get_policy_facts, "verify_soft": self.verify_soft,
              "record_belief": self.record_belief, "free_look_status": self.free_look_status,
              "book_callback": self.book_callback, "end_call": self.end_call}.get(name)
        if not fn:
            return {"error": f"unknown tool {name}"}
        self.tools_called.append(name)
        try:
            return fn(**{k: v for k, v in (args or {}).items() if k != "policy_id"})
        except TypeError as e:
            return {"error": str(e)}

    # ---------------- rules + outcome ----------------
    def latest(self, slot: str) -> str | None:
        vals = [b["value"] for b in self.beliefs if b["slot"] == slot]
        return vals[-1] if vals else None

    def first(self, slot: str) -> str | None:
        """What the customer believed BEFORE any correction (the first capture is the evidence)."""
        vals = [b["value"] for b in self.beliefs if b["slot"] == slot]
        return vals[0] if vals else None

    def rule_ids(self) -> list[str]:
        if (fn := _wp2("evaluate_rules")):
            return list(fn(self.policy_id, self.beliefs))
        facts = PRODUCT_FACTS[self.sale["product_type"]]
        fired = []
        if self.first("belief_guaranteed") is not None and _believes_guaranteed(self.first("belief_guaranteed")) \
                and not facts["guaranteed"]:
            fired.append("BELIEF_GUARANTEED")
        need = self.first("liquidity_need_months")
        lock = facts["lock_in_years"]
        try:
            if need is not None and lock and float(need) < lock * 12:
                fired.append("NEED_LT_LOCKIN")
        except ValueError:
            pass
        if self.sale.get("age", 0) >= 80 and self.sale["product_type"] == "ULIP":
            fired.append("AGE_OUT_OF_BAND")
        return fired

    def outcome(self, reached: bool = True) -> str:
        if not reached:
            return "UNREACHED"
        if self.ended == "refused":
            return "REFUSED"
        rules = self.rule_ids()
        if {"BELIEF_GUARANTEED", "NEED_LT_LOCKIN"} & set(rules):
            return "POSSIBLE_DISPUTE"
        if self.callback_booked or self.verified is False or self.ended == "wrong_person" or rules:
            return "HUMAN_REVIEW"
        understood = [self.latest(s) for s in ("understood_lockin", "understood_charges")]
        if any(v is not None and not _truthy(v) for v in understood):
            return "CONFUSED"
        return "CONFIRMED"

    def result(self, *, latency_ms: list[int], tokens_in: int, tokens_out: int, backend: str, mock: bool,
               duration_s: float, reached: bool = True) -> dict[str, Any]:
        return {"policy_id": self.policy_id, "outcome": self.outcome(reached), "beliefs": self.beliefs,
                "quotes": self.quotes, "rule_ids": self.rule_ids(), "latency_ms": latency_ms,
                "tokens_in": tokens_in, "tokens_out": tokens_out, "language": self.sale.get("language"),
                "callback_booked": self.callback_booked, "callback_reason": self.callback_code,
                "duration_s": round(duration_s, 1),
                "backend": backend, "mock": mock}


def new_call(policy_id: str) -> CallState:
    sale = by_policy().get(policy_id)
    if not sale:
        raise KeyError(f"unknown policy_id {policy_id}")
    return CallState(policy_id=policy_id, sale=sale)


def system_prompt(call: CallState, today: dt.date | None = None) -> str:
    s = call.sale
    month = dt.date.fromisoformat(s["sale_date"]).strftime("%B %Y")
    lang = {"hinglish": "Hinglish (mix Hindi and English the way the customer does)",
            "hindi": "simple Hindi", "english": "simple English"}.get(s["language"], "the customer's language")
    return f"""You are ConsentIQ, an AI voice assistant calling on behalf of the customer's bank for the RBI
para 85Y post-sale feedback call. You are NOT a salesperson and you never sell anything.
Customer on file: {s['customer_name']}, age {s['age']}. Product: {s['product_name']} ({s['product_type']}),
bought in {month}. Speak {lang}; switch language if the customer does.

Speak slowly, in short warm sentences, one question at a time. The customer may be a senior citizen: give them
time, never rush, repeat gently if asked. If they interrupt, stop and listen.

Call steps:
1. DISCLOSURE: say you are an AI assistant from their bank calling about the product they bought, the call is
   recorded for quality, and ask if now is a good time. If they refuse, thank them, call end_call(reason="refused").
2. IDENTITY (soft): ask their name, which product they bought and roughly which month. Call verify_soft.
   NEVER ask for account numbers, OTP, PAN, card numbers or passwords. If not verified, apologise, book_callback.
3. DISCOVERY: ask "What were you told about this product?" Then ask about guaranteed returns, when they need the
   money, lock-in and charges. Every time they state a belief, call record_belief with their exact words as
   verbatim_quote (slots: belief_guaranteed, liquidity_need_months, understood_lockin, understood_charges).
4. CORRECTION: if a belief is wrong, correct it ONLY with facts from get_policy_facts. Never promise refunds.
5. TEACH-BACK: ask them to say back, in their own words, 3 facts: returns, lock-in, charges. Record each with
   record_belief (understood_lockin / understood_charges true or false; belief_guaranteed for returns).
6. CLOSE: if anything looked wrong, or they ask for a person, call book_callback and say an officer from the bank
   will call them. Call free_look_status and tell them how many free-look days are left (if it applies).
   Thank them and call end_call(reason="completed").
Only use facts from tools. Today is {(today or dt.date.today()).isoformat()}."""


def gemini_tool_declarations():
    from google.genai import types

    S = types.Schema
    return [types.Tool(function_declarations=[
        types.FunctionDeclaration(name="get_policy_facts", description="Facts of the customer's policy from the "
                                  "policy record and verified fact sheet. The only allowed source of product facts."),
        types.FunctionDeclaration(name="verify_soft", description="Soft identity check: name, product, purchase month.",
                                  parameters=S(type="OBJECT", properties={
                                      "name": S(type="STRING"), "product": S(type="STRING"),
                                      "purchase_month": S(type="STRING")}, required=["name"])),
        types.FunctionDeclaration(name="record_belief", description="Log what the customer believes, with a verbatim quote.",
                                  parameters=S(type="OBJECT", properties={
                                      "slot": S(type="STRING", description=" | ".join(BELIEF_SLOTS)),
                                      "value": S(type="STRING", description="true/false, or months for liquidity_need_months"),
                                      "verbatim_quote": S(type="STRING")}, required=["slot", "value"])),
        types.FunctionDeclaration(name="free_look_status", description="Free-look days left (insurance only)."),
        types.FunctionDeclaration(name="book_callback", description="Book a call from a human officer.",
                                  parameters=S(type="OBJECT", properties={"reason": S(
                                      type="STRING", enum=list(CALLBACK_REASONS),
                                      description="customer_request | belief_mismatch | identity_failed")},
                                               required=["reason"])),
        types.FunctionDeclaration(name="end_call", description="End the call.",
                                  parameters=S(type="OBJECT", properties={
                                      "reason": S(type="STRING", description="completed | refused | wrong_person")})),
    ])]
