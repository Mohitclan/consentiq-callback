"""Scripted conversation with the real Planner agent (needs GEMINI_API_KEY in .env + scripts/run_local.py running).

Prints every tool call the model makes, so we can see whether it follows the golden path.
When ADK asks for the officer's confirmation (approve_case), the script answers like the officer clicking Confirm.

    python scripts/chat_smoke.py                 # analyst + officer golden path
    python scripts/chat_smoke.py "your message"  # one-off messages, same session
"""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
os.environ.setdefault("CONSENTIQ_TODAY", "2026-11-28")

from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import types  # noqa: E402

from app.planner.agent import root_agent  # noqa: E402

CONFIRM = "adk_request_confirmation"
SCRIPT = [
    "Run the post-sale callbacks for customers aged 60 and above who bought in November. Sample 8.",
    "Looks good, start the campaign. Call it 'Seniors Nov 2026'.",
    "How is the campaign going?",
    "Show me the flagged cases.",
    "I'm officer OFF-301. Open the most urgent case.",
    "Refund review. The customer was clearly told it was FD-like and guaranteed.",
    "Which RMs need coaching?",
    "Draft the half-yearly report for June to November 2026 and make the audit pack for the case I decided.",
]


def short(obj, n=300) -> str:
    s = json.dumps(obj, ensure_ascii=False, default=str)
    return s if len(s) <= n else s[:n] + "…"


async def main(turns: list[str]) -> None:
    runner = InMemoryRunner(agent=root_agent, app_name="consentiq")
    session = await runner.session_service.create_session(app_name="consentiq", user_id="local-dev")
    for text in turns:
        print(f"\n>>> USER: {text}")
        message = types.Content(role="user", parts=[types.Part(text=text)])
        while message is not None:
            pending = None
            async for event in runner.run_async(user_id="local-dev", session_id=session.id, new_message=message):
                for part in (event.content.parts if event.content else []) or []:
                    if part.function_call:
                        fc = part.function_call
                        if fc.name == CONFIRM:
                            pending = fc
                            print(f"    [ADK asks the officer to confirm: {short(fc.args, 200)}]")
                        else:
                            print(f"    -> tool {fc.name}({short(fc.args, 200)})")
                    elif part.function_response and part.function_response.name != CONFIRM:
                        print(f"    <- {part.function_response.name}: {short(part.function_response.response)}")
                    elif part.text and event.author != "user" and not part.thought:
                        print(f"<<< AGENT: {part.text.strip()}")
            message = None
            if pending is not None:
                print("    [officer clicks Confirm]")
                message = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
                    id=pending.id, name=CONFIRM, response={"confirmed": True}))])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or SCRIPT))
