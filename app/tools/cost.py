"""Cost per call (WP2, jury ask #2): Gemini tokens + call minutes → ₹ per call, vs a telephony per-minute price.

    python -m app.tools.cost eval/results/<run>/calls.jsonl      # simulator run
    python -m app.tools.cost var/calls                            # web calls saved by the bridge
Writes a markdown table next to the input (cost_report.md) and prints it. Mock calls are listed but excluded from
the totals. Live tokens are priced at the audio rates (an upper bound: some tokens are text/system prompt).
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys
from typing import Any

from .data import DATA


def load_pricing() -> dict[str, Any]:
    return json.loads((DATA / "pricing.json").read_text(encoding="utf-8"))


def load_calls(path: pathlib.Path) -> list[dict[str, Any]]:
    if path.is_dir():
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(path.glob("*.json"))]
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def call_cost(c: dict[str, Any], pr: dict[str, Any]) -> dict[str, Any]:
    live, flash = pr["models"]["live_native_audio"], pr["models"]["post_call_flash"]
    pc = c.get("post_call_check") or {}
    p_in, p_out = pc.get("tokens_in", 0) or 0, pc.get("tokens_out", 0) or 0
    l_in, l_out = max((c.get("tokens_in") or 0) - p_in, 0), max((c.get("tokens_out") or 0) - p_out, 0)
    usd = (l_in * live["usd_per_1m_input"] + l_out * live["usd_per_1m_output"]
           + p_in * flash["usd_per_1m_input"] + p_out * flash["usd_per_1m_output"]) / 1e6
    minutes = (c.get("duration_s") or c.get("wall_s") or 0) / 60
    tel = pr["telephony"]["inr_per_min"]
    return {"policy_id": c.get("policy_id"), "persona": c.get("persona"), "condition": c.get("condition"),
            "outcome": c.get("outcome"), "mock": bool(c.get("mock")), "backend": c.get("backend"),
            "tokens_in": c.get("tokens_in") or 0, "tokens_out": c.get("tokens_out") or 0, "minutes": round(minutes, 2),
            "ai_inr": round(usd * pr["usd_inr"], 2),
            "telephony_inr": None if tel is None else round(tel * minutes, 2)}


def report(calls: list[dict[str, Any]], pr: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    rows = [call_cost(c, pr) for c in calls]
    real = [r for r in rows if not r["mock"] and r["outcome"] != "UNREACHED"]
    tel_known = pr["telephony"]["inr_per_min"] is not None
    summ: dict[str, Any] = {"calls": len(rows), "priced_calls": len(real), "verified_prices": pr["verified"]}
    if real:
        ai = [r["ai_inr"] for r in real]
        mins = [r["minutes"] for r in real]
        summ.update(ai_inr_median=round(statistics.median(ai), 2), ai_inr_mean=round(statistics.mean(ai), 2),
                    minutes_median=round(statistics.median(mins), 2))
        if tel_known:
            tot = [r["ai_inr"] + (r["telephony_inr"] or 0) for r in real]
            summ.update(total_inr_median=round(statistics.median(tot), 2), total_inr_mean=round(statistics.mean(tot), 2))
    flag = "" if pr["verified"] else "\n> **UNVERIFIED PRICES** – check app/data/pricing.json against the official pages, then set verified=true.\n"
    lines = ["# Cost per call", flag,
             f"Calls: {summ['calls']} · priced (real, reached): {summ['priced_calls']} · USD→INR {pr['usd_inr']} · "
             f"telephony ₹/min: {pr['telephony']['inr_per_min'] if tel_known else 'not set'}", ""]
    if real:
        lines.append(f"**Median AI cost ₹{summ['ai_inr_median']} / call** (mean ₹{summ['ai_inr_mean']}, median "
                     f"{summ['minutes_median']} min)" + (f" · **with telephony ₹{summ['total_inr_median']} / call**"
                                                         if tel_known else ""))
    else:
        lines.append("No real (non-mock) reached calls yet – run the simulator with --backend adk_live.")
    lines += ["", "| policy | persona | condition | outcome | backend | tokens in/out | min | AI ₹ | phone ₹ |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['policy_id']} | {r['persona'] or ''} | {r['condition'] or ''} | {r['outcome']} | "
                     f"{r['backend']}{' (MOCK)' if r['mock'] else ''} | {r['tokens_in']}/{r['tokens_out']} | "
                     f"{r['minutes']} | {r['ai_inr']} | {'' if r['telephony_inr'] is None else r['telephony_inr']} |")
    return "\n".join(lines) + "\n", summ


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    path = pathlib.Path(sys.argv[1])
    text, _ = report(load_calls(path), load_pricing())
    out = (path if path.is_dir() else path.parent) / "cost_report.md"
    out.write_text(text, encoding="utf-8")
    print(text + f"\nwritten: {out}")


if __name__ == "__main__":
    main()
