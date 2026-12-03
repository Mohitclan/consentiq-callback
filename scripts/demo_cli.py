"""WP3 golden path without an LLM: calls the same tool functions the Planner agent uses, step by step.

Needs the back end running (python scripts/run_local.py). Useful to check the wiring, and as a video fallback.
    python scripts/demo_cli.py
"""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ.setdefault("CONSENTIQ_TODAY", "2026-11-28")

from app.planner import tools  # noqa: E402


def show(title: str, data) -> None:
    print(f"\n=== {title} ===")
    print(json.dumps(data, indent=1, ensure_ascii=False)[:2500])


def main() -> None:
    show("1. Analyst: last week's sales, customers 60+",
         {k: v for k, v in tools.query_sales(sold_from="2026-11-21", sold_to="2026-11-28", min_age=60).items()
          if k != "rows"})
    sample = tools.draw_sample(sample_size=8, min_age=60, sold_from="2026-11-01")
    show("2. Seeded risk-weighted sample", sample)
    camp = asyncio.run(tools.start_campaign(sample["sample_id"], "Senior customers, November sales"))
    show("3. Campaign sent to voice agent over A2A", camp)
    if "error" in camp:
        sys.exit("Is the back end running?  python scripts/run_local.py")
    for _ in range(60):
        st = asyncio.run(tools.campaign_status(camp["campaign_id"]))
        if st["status"] in ("completed", "failed"):
            break
        time.sleep(0.5)
    show("4. Results pushed back per call", st)
    flags = tools.list_flags(campaign_id=camp["campaign_id"])
    show("5. Flagged cases for officers", flags)
    if not flags["cases"]:
        return
    case = flags["cases"][0]
    show("6. Officer OFF-301 opens the top case", tools.open_case(case["case_id"], officer_id="OFF-301"))
    decision = "refund_review" if case["dispute_confirmed"] else "re_explain_call"
    show(f"7. Officer decides: {decision} (in the agent UI this needs an explicit confirm click)",
         tools.approve_case(case["case_id"], decision, note="Customer was told it was FD-like and guaranteed",
                            officer_id="OFF-301"))
    show("8. Audit pack", tools.audit_pack(case["case_id"]))
    show("9. RM coaching signals", tools.rm_pattern("rm"))
    show("10. Half-yearly report draft", tools.draft_report("2026-06-01", time.strftime("%Y-%m-%d")))


if __name__ == "__main__":
    main()
