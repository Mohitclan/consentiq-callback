"""ADK voice agent for one call: the ¶85Y script, senior pacing, soft identity, teach-back, tools.

Tools are thin wrappers over the call's CallState (app/ui/standin_agent.py), which itself uses Raj's WP2
functions from app.tools when they exist. Product facts come ONLY from get_policy_facts; rules + outcome are
computed in code after the call, never by the model.
"""
from __future__ import annotations

import datetime as dt
import os
from typing import Any, Awaitable, Callable

from app.ui.standin_agent import CallState, system_prompt

OnTool = Callable[[str, dict[str, Any], dict[str, Any]], Awaitable[None]]
KICKOFF = "(The call has connected. The customer said hello. Start with step 1, DISCLOSURE.)"

# Added on top of the shared call script. No curly braces (ADK would treat them as state placeholders).
VOICE_RULES = """
Privacy and identity (strict – a son, neighbour or fraudster may have picked up):
- You may ask for the customer by first name to reach the right person. NEVER say the product, product name,
  amount, premium or purchase month before verify_soft returns verified=true.
- Identity questions are OPEN: "Kripya apna poora naam bataiye", then "Aapne bank se kaunsa product liya tha, aur
  lagbhag kis mahine?" Never read details out for them to confirm ("Aapne November mein ULIP liya tha?" is forbidden).
- If they cannot say it, apologise, book_callback with reason identity_failed, and end the call.

Discovery: ask ONE open question first and give no options: "Aapko is product ke baare mein kya bataya gaya tha?"
Record what they say. Only then ask specific follow-ups (returns, when they need the money, lock-in, charges).

Officer call-back: book_callback reason must be exactly one of customer_request (they asked for a person),
belief_mismatch (a wrong belief about returns, lock-in or need for the money), identity_failed. Never invent a reason.
Before you end a completed call: if identity was verified, call free_look_status and tell them the days left.

How you speak (this is a phone call with a possibly elderly customer):
- Short sentences, max ~20 words each, then stop and wait.
- ONE question per turn, always. Ask the teach-back facts one by one, never two together. If they do not answer,
  rephrase that same single question more simply.
- Pause-friendly: if the customer goes quiet mid-sentence, they are thinking. Do not fill the silence.
- If they interrupt you, stop at once and answer what they said; do not restart your previous sentence.
- If you did not hear clearly (noise, traffic, cooker whistle), say so and ask them to repeat. Never guess an answer.
- Mirror their language (Hindi, English or Hinglish, even mid-sentence).
- Numbers slowly and in words where natural ("paanch saal", "five years").

Teach-back (the heart of the call) – after any correction, ask for the 3 facts ONE at a time, in their words:
  1. returns – "Apne shabdon mein bataiye, isme returns guaranteed hain ya market ke hisaab se?"
  2. lock-in – "Aur paisa kitne saal ke liye lock hai?"
  3. charges – "Aur isme kaun se charges katte hain?"
  After each answer call record_belief (belief_guaranteed for returns; understood_lockin / understood_charges as
  true or false). If an answer is wrong, re-explain once from get_policy_facts and ask that one fact again.
- Call record_belief for the FIRST thing they say they were told, before you correct it; that is the evidence.
  For belief_guaranteed the value is exactly "true" (they believe returns are guaranteed / like an FD / fixed) or
  "false" (they know it is market-linked). Put their own words in verbatim_quote, never in value.
- When they say when they need the money ("do saal mein beti ki shaadi"), record liquidity_need_months as a number.
- Never mention rule names, outcome codes, refunds or mis-selling. Never blame the salesperson.
- If they ask for a human at any point: book_callback, tell them an officer will call, then close.
"""


def bank_name() -> str:
    return os.environ.get("BANK_NAME", "Sahyog Bank")  # synthetic demo bank


def facts_block(call: CallState) -> str:
    """Policy facts injected at call start so every correction is grounded (get_policy_facts stays available)."""
    f = call.get_policy_facts()
    keep = ("product", "product_type", "guaranteed", "returns", "lock_in_years", "lockin", "charges", "term_years",
            "free_look_days", "fact_sheet_version")
    return "\n".join(f"  {k}: {f[k]}" for k in keep if k in f)


def instruction(call: CallState, today: dt.date | None = None) -> str:
    return (system_prompt(call, today) + "\n" + VOICE_RULES +
            f"\nYou call from {bank_name()}. Say the bank's name in your first sentence." +
            "\nPolicy facts (policy record + verified fact sheet; the ONLY facts you may state, and only after identity "
            "is verified):\n" + facts_block(call))


def make_tools(call: CallState, on_tool: OnTool) -> list:
    async def _run(name: str, args: dict[str, Any]) -> dict[str, Any]:
        out = call.call_tool(name, args)
        await on_tool(name, args, out)
        return out

    async def get_policy_facts() -> dict:
        """Facts of this customer's policy from the policy record and the verified fact sheet.
        The ONLY allowed source of product facts (returns, lock-in, charges, guarantee)."""
        return await _run("get_policy_facts", {})

    async def verify_soft(name: str, product: str = "", purchase_month: str = "") -> dict:
        """Soft identity check with what the customer said: their name, which product, roughly which month.
        Never ask for account numbers, OTP, PAN, card numbers or passwords."""
        return await _run("verify_soft", {"name": name, "product": product, "purchase_month": purchase_month})

    async def record_belief(slot: str, value: str, verbatim_quote: str = "") -> dict:
        """Log what the customer believes, with their exact words.

        Args:
          slot: one of belief_guaranteed | liquidity_need_months | understood_lockin | understood_charges
          value: "true"/"false", or a number of months for liquidity_need_months
          verbatim_quote: the customer's exact words (any language)
        """
        return await _run("record_belief", {"slot": slot, "value": value, "verbatim_quote": verbatim_quote})

    async def free_look_status() -> dict:
        """Free-look days left on this policy (insurance only; mutual funds have none)."""
        return await _run("free_look_status", {})

    async def book_callback(reason: str) -> dict:
        """Book a call from a human officer of the bank (independent of sales).

        Args:
          reason: exactly one of customer_request | belief_mismatch | identity_failed
        """
        return await _run("book_callback", {"reason": reason})

    async def end_call(reason: str = "completed") -> dict:
        """End the call after the goodbye. reason: completed | refused | wrong_person"""
        return await _run("end_call", {"reason": reason})

    return [get_policy_facts, verify_soft, record_belief, free_look_status, book_callback, end_call]


def build_agent(call: CallState, on_tool: OnTool, model: str, today: dt.date | None = None):
    from google.adk.agents import Agent

    text = instruction(call, today)
    return Agent(name="consentiq_callback_voice", model=model,
                 description="RBI para 85Y post-sale feedback call with spoken teach-back",
                 instruction=lambda _ctx: text,  # provider callable → no {state} templating
                 tools=make_tools(call, on_tool))
