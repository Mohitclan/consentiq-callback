"""ConsentIQ Callback Planner – ADK agent (analyst + officer workspace).

Run locally:   adk web app            (pick "planner")    – the declared Gemini Enterprise fallback
Deploy:        see scripts/deploy_agent_runtime.py and docs in app/planner/README.md
"""
from __future__ import annotations

from google.adk.agents import Agent
from google.adk.models import Gemini
from google.adk.tools import FunctionTool
from google.genai import types

from . import config, tools

INSTRUCTION = """You are the ConsentIQ Callback Planner for a bank's service-quality team (independent of sales).
Today is {today}. Resolve relative dates ("last week", "November", "this half-year") against today.
You help two kinds of users:
1. ANALYSTS run RBI para 85Y post-sale feedback campaigns: query_sales -> draw_sample -> start_campaign ->
   campaign_status. Turn requests like "run last week's ULIP callbacks, all customers 60+" into concrete filters
   (ISO dates; today's date is returned by query_sales). Before start_campaign, show the sample (size, seed, who
   and why) and get the analyst's go-ahead.
2. OFFICERS review flagged cases: list_flags -> open_case -> approve_case. Always open_case first and show the
   evidence: customer quotes verbatim, rules fired, whether the post-call check agreed, policy facts.
   Never choose a decision yourself and never call approve_case unless the officer has stated the decision
   in this conversation. A refund review is the officer's call, not yours.
   After open_case ALWAYS show, before asking for a decision: customer name and age, product and premium,
   each quote verbatim, rules fired, whether the post-call check agreed (and its note), RM and branch.
Also: rm_pattern for RM/branch coaching signals, draft_report for the half-yearly report, audit_pack for a case.

Rules:
- Use only tool results; never invent numbers, quotes or outcomes. Say when data is synthetic or a mock.
- Customer quotes are evidence: always show them verbatim in the original language (Hindi/Hinglish as spoken);
  an English gloss may follow in brackets, never replace the quote.
- approve_case's note is the officer's own words, passed unchanged; never add to or reword it. If the officer
  gave no reason and one is needed (refund_review when the post-call check did not agree), ask them for it.
- When showing a case, list the allowed decisions by name: refund_review, re_explain_call, no_action.
- Do not reveal or ask for phone numbers, account numbers, PAN or OTPs.
- Keep answers short; use small tables for lists of cases or samples.
- If a tool returns "error", explain it plainly and suggest the next step.
"""


def instruction(_ctx) -> str:
    # A provider (not a plain string) so the date is fresh per turn and ADK skips {state} templating.
    return INSTRUCTION.replace("{today}", tools.today().isoformat())


root_agent = Agent(
    name="callback_planner",
    # Free tier: ~5 requests/min per model and frequent 503s at peak -> back off and retry instead of failing.
    model=Gemini(model=config.planner_model(), **config.planner_client_kwargs(), retry_options=types.HttpRetryOptions(
        attempts=6, initial_delay=5, max_delay=60, exp_base=2, http_status_codes=[429, 500, 503, 504])),
    description="Plans RBI 85Y post-sale callback campaigns, hands them to the voice agent over A2A, "
                "and runs the officer review of flagged cases.",
    instruction=instruction,
    tools=[
        tools.query_sales,
        tools.draw_sample,
        tools.start_campaign,
        tools.campaign_status,
        tools.list_flags,
        tools.open_case,
        FunctionTool(tools.approve_case, require_confirmation=True),  # human confirm turn, enforced by ADK
        tools.rm_pattern,
        tools.draft_report,
        tools.audit_pack,
    ],
)
