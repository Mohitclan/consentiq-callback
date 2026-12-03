"""Post-call check: a second, independent Gemini Flash pass reads the transcript and extracts the same belief
slots. The rules run in code on BOTH captures; a dispute is only "confirmed" when they agree (contract field
post_call_check.agrees). The model never decides the outcome.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from app.ui.standin_agent import CallState

from . import settings

log = logging.getLogger("voice.post_call")
DISPUTE_RULES = {"BELIEF_GUARANTEED", "NEED_LT_LOCKIN"}

PROMPT = """You audit a recorded post-sale feedback call between a bank's AI assistant and a customer.
Read the transcript and report what the CUSTOMER said, not what the assistant said. Use null when the customer
did not say it. Values:
- belief_guaranteed: what the customer FIRST said they were told/believed about returns before any correction:
  true if they believed returns are guaranteed/fixed/like an FD, false if they said market-linked/not guaranteed.
- liquidity_need_months: in how many months they need this money (number), if they said.
- understood_lockin: at the end, did they correctly say the lock-in back? true/false.
- understood_charges: at the end, did they correctly say that charges apply? true/false.
- quotes: up to 3 short verbatim customer quotes that support the values above.
Policy facts for reference: {facts}
Transcript (role: text):
{transcript}"""


def _schema():
    from google.genai import types

    S = types.Schema
    return S(type="OBJECT", properties={
        "belief_guaranteed": S(type="BOOLEAN", nullable=True),
        "liquidity_need_months": S(type="NUMBER", nullable=True),
        "understood_lockin": S(type="BOOLEAN", nullable=True),
        "understood_charges": S(type="BOOLEAN", nullable=True),
        "quotes": S(type="ARRAY", items=S(type="STRING")),
    })


def beliefs_from_extraction(x: dict[str, Any]) -> list[dict[str, str]]:
    out = []
    for slot in ("belief_guaranteed", "liquidity_need_months", "understood_lockin", "understood_charges"):
        v = x.get(slot)
        if v is None:
            continue
        if isinstance(v, bool):
            v = "true" if v else "false"
        elif isinstance(v, float) and v.is_integer():
            v = int(v)
        out.append({"slot": slot, "value": str(v)})
    return out


def compare(call: CallState, extraction: dict[str, Any]) -> dict[str, Any]:
    """Run the code rules on the post-call capture and compare the dispute rules with the live capture."""
    shadow = CallState(policy_id=call.policy_id, sale=call.sale, beliefs=beliefs_from_extraction(extraction))
    live, post = set(call.rule_ids()) & DISPUTE_RULES, set(shadow.rule_ids()) & DISPUTE_RULES
    return {"agrees": live == post, "live_rules": sorted(live), "post_rules": sorted(post),
            "beliefs": shadow.beliefs, "quotes": list(extraction.get("quotes") or [])[:3]}


async def run(call: CallState, transcript: list[dict[str, str]]) -> dict[str, Any] | None:
    """Returns post_call_check dict, or None when there is nothing to check / no credentials."""
    if not transcript or not any(t["role"] == "customer" and t["text"].strip() for t in transcript):
        return None
    if not settings.auth_mode():
        return None
    from google.genai import types

    text = "\n".join(f"{t['role']}: {t['text']}" for t in transcript if t["text"].strip())
    prompt = PROMPT.replace("{facts}", json.dumps(call.get_policy_facts(), ensure_ascii=False)) \
                   .replace("{transcript}", text)
    client = settings.client(retries=2, text=True)
    last_err, resp, extraction, model = None, None, None, settings.post_call_model()
    for model in settings.post_call_fallbacks():  # busy (503) / unavailable (404) models fall through
        try:
            resp = await client.aio.models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(temperature=0, response_mime_type="application/json",
                                                   response_schema=_schema()))
            extraction = json.loads(resp.text or "{}")
            break
        except Exception as e:  # noqa: BLE001 – a failed check must not lose the call
            last_err = e
            log.warning("post-call check with %s failed: %s", model, str(e)[:160])
    if extraction is None:
        return {"agrees": None, "model": model, "error": f"{type(last_err).__name__}: {last_err}"[:200]}
    out = compare(call, extraction)
    u = getattr(resp, "usage_metadata", None)
    out.update(model=model, tokens_in=getattr(u, "prompt_token_count", 0) or 0,
               tokens_out=getattr(u, "candidates_token_count", 0) or 0)
    return out
