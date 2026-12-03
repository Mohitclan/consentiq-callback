"""Eval report for a simulator run: dispute recall, false disputes, outcome accuracy, latency p50/p95 by noise.

    python eval/report.py eval/results/<run_id>        # writes report.md + summary.json in that folder
    python eval/report.py --latest

Definitions (keep these identical in README / video captions):
  dispute recall    = calls whose persona SHOULD be a dispute and ended POSSIBLE_DISPUTE / all such calls
  false disputes    = calls ending POSSIBLE_DISPUTE whose persona should NOT be a dispute / all non-dispute calls
  rule recall       = expected rule ids found in the result / all expected rule ids
  outcome accuracy  = outcome == expected outcome
  latency           = last voiced sample of the persona's line -> first agent audio frame (simulator clock, local)
"""
from __future__ import annotations

import collections
import json
import pathlib
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
OUTCOMES = ["CONFIRMED", "CONFUSED", "POSSIBLE_DISPUTE", "HUMAN_REVIEW", "REFUSED", "UNREACHED"]


def pct(xs: list[float], q: float) -> float | None:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


def ratio(a: int, b: int) -> str:
    return f"{a}/{b} ({a / b:.0%})" if b else "n/a"


def metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    done = [r for r in rows if r.get("outcome") and not r.get("error")]
    disp = [r for r in done if r["expected"]["outcome"] == "POSSIBLE_DISPUTE"]
    non = [r for r in done if r["expected"]["outcome"] != "POSSIBLE_DISPUTE"]
    exp_rules = sum(len(r["expected"]["rule_ids"]) for r in done)
    hit_rules = sum(len(set(r["expected"]["rule_ids"]) & set(r.get("rule_ids") or [])) for r in done)
    lat = [x for r in done for x in r.get("sim_latency_ms", [])]
    srv = [x for r in done for x in r.get("server_latency_ms", [])]
    return {
        "calls": len(rows), "completed": len(done), "errors": len(rows) - len(done),
        "outcome_correct": sum(r["outcome"] == r["expected"]["outcome"] for r in done),
        "disputes_expected": len(disp), "disputes_caught": sum(r["outcome"] == "POSSIBLE_DISPUTE" for r in disp),
        "non_disputes": len(non), "false_disputes": sum(r["outcome"] == "POSSIBLE_DISPUTE" for r in non),
        "rules_expected": exp_rules, "rules_found": hit_rules,
        "latency_n": len(lat), "latency_p50": pct(lat, .5), "latency_p95": pct(lat, .95),
        "server_p50": pct(srv, .5), "server_p95": pct(srv, .95),
        "tokens_in_avg": round(sum(r.get("tokens_in") or 0 for r in done) / len(done)) if done else None,
        "tokens_out_avg": round(sum(r.get("tokens_out") or 0 for r in done) / len(done)) if done else None,
    }


def load(run_dir: pathlib.Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = [json.loads(line) for line in (run_dir / "calls.jsonl").read_text(encoding="utf-8").splitlines() if line]
    meta_p = run_dir / "meta.json"
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {"run_id": run_dir.name}
    return rows, meta


def fmt_ms(v: Any) -> str:
    return "–" if v is None else f"{v:,}"


def write_report(run_dir: pathlib.Path) -> pathlib.Path:
    run_dir = pathlib.Path(run_dir)
    rows, meta = load(run_dir)
    order = {c: i for i, c in enumerate(meta.get("conditions") or sorted({r["condition"] for r in rows}))}
    any_mock = any(r.get("mock") for r in rows)
    m = metrics(rows)
    by_cond = {c: metrics([r for r in rows if r["condition"] == c]) for c in sorted(order, key=order.get)}
    models = sorted({r.get("model") for r in rows if r.get("model")})

    L: list[str] = [f"# ConsentIQ Callback – simulator eval `{meta['run_id']}`", ""]
    if any_mock:
        L += ["> **MOCK RUN – pipeline check only.** The agent was the offline mock: outcomes come from",
              "> `app/voice_mock/mock_calls.json` (scripted to match the personas) and the agent voice is a tone.",
              "> Accuracy here is true by construction and latency is the mock's own timing. **Do not quote these",
              "> numbers as results.** Re-run with `--backend gemini_live` (or the WP1 agent) for real numbers.", ""]
    L += [f"- Agent backend: **{meta.get('backend')}**" + (f" · model `{', '.join(models)}`" if models else ""),
          f"- Persona mode: **{meta.get('persona_mode')}** (clips = scripted TTS lines, macOS Lekha/Rishi voices; "
          "live = second Gemini Live voice)",
          f"- Conditions: {', '.join(order)} · agent silence window {meta.get('silence_ms')} ms · seed {meta.get('seed')}",
          f"- Calls: {m['calls']} ({m['completed']} completed, {m['errors']} errors)", "",
          "## Headline", "",
          "| Metric | Value |", "|---|---|",
          f"| Dispute recall | {ratio(m['disputes_caught'], m['disputes_expected'])} |",
          f"| False disputes | {ratio(m['false_disputes'], m['non_disputes'])} |",
          f"| Rule recall | {ratio(m['rules_found'], m['rules_expected'])} |",
          f"| Outcome accuracy | {ratio(m['outcome_correct'], m['completed'])} |",
          f"| Latency p50 / p95 (simulator clock, n={m['latency_n']}) | {fmt_ms(m['latency_p50'])} / "
          f"{fmt_ms(m['latency_p95'])} ms |",
          f"| Latency p50 / p95 (bridge clock) | {fmt_ms(m['server_p50'])} / {fmt_ms(m['server_p95'])} ms |",
          f"| Tokens per call (avg in / out) | {fmt_ms(m['tokens_in_avg'])} / {fmt_ms(m['tokens_out_avg'])} |",
          "", "## By noise condition", "",
          "| Condition | Calls | Outcome acc. | Dispute recall | False disputes | p50 ms | p95 ms |",
          "|---|---|---|---|---|---|---|"]
    for c, x in by_cond.items():
        L.append(f"| {c} | {x['completed']}/{x['calls']} | {ratio(x['outcome_correct'], x['completed'])} | "
                 f"{ratio(x['disputes_caught'], x['disputes_expected'])} | "
                 f"{ratio(x['false_disputes'], x['non_disputes'])} | {fmt_ms(x['latency_p50'])} | "
                 f"{fmt_ms(x['latency_p95'])} |")

    L += ["", "## By persona", "", "| Persona | Expected | " + " | ".join(by_cond) + " |",
          "|---|---|" + "---|" * len(by_cond)]
    personas = list(dict.fromkeys(r["persona"] for r in rows))
    for p in personas:
        exp = next(r["expected"] for r in rows if r["persona"] == p)
        cells = []
        for c in by_cond:
            r = next((r for r in rows if r["persona"] == p and r["condition"] == c), None)
            if not r:
                cells.append("–")
            elif r.get("error"):
                cells.append(f"error: {r['error'][:40]}")
            else:
                mark = "✓" if r["outcome"] == exp["outcome"] else "✗"
                rules = f" {','.join(r['rule_ids'])}" if r.get("rule_ids") else ""
                cells.append(f"{mark} {r['outcome']}{rules}")
        L.append(f"| {p} | {exp['outcome']} {','.join(exp['rule_ids'])} | " + " | ".join(cells) + " |")

    conf = collections.Counter((r["expected"]["outcome"], r.get("outcome") or "ERROR") for r in rows)
    got_cols = [o for o in OUTCOMES + ["ERROR"] if any(k[1] == o for k in conf)]
    L += ["", "## Confusion (rows = expected, columns = got)", "",
          "| Expected | " + " | ".join(got_cols) + " |", "|---|" + "---|" * len(got_cols)]
    for e in [o for o in OUTCOMES if any(k[0] == o for k in conf)]:
        L.append(f"| {e} | " + " | ".join(str(conf.get((e, g), 0) or "") for g in got_cols) + " |")

    barge = [r for r in rows if r["persona"] == "interrupter" and not r.get("error")]
    if barge:
        L += ["", f"Barge-in: the interrupter persona triggered `interrupted` in "
                  f"{sum(r['interrupted'] > 0 for r in barge)}/{len(barge)} calls."]
    errs = [r for r in rows if r.get("error")]
    if errs:
        L += ["", "## Errors", ""] + [f"- {r['persona']} / {r['condition']}: {r['error']}" for r in errs]
    L += ["", "## Method and limits", "",
          "- Personas and policies are synthetic (`eval/personas.json`, `app/planner/demo_data/sales.json`).",
          "- Clip mode voices are macOS TTS, not real senior speech; slow-senior pacing is a slower TTS rate plus "
          "longer pauses.",
          "- Noise is generated (`eval/noise.py`: traffic rumble + horns; pressure-cooker whistle + clatter) and mixed "
          "into each customer utterance at the stated SNR; the line is silent between utterances.",
          "- Latency is measured on this machine to a local bridge; the phone leg (PSTN / Exotel) is not included.",
          "- Ground truth = the persona's intended outcome; one call per persona per condition.",
          "- Cost per call (₹): WP2 `app/tools/cost.py` from the token counts above (see cost_report.md).", ""]
    try:  # WP2 cost table next to the report
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
        from app.tools import cost

        ctext, csum = cost.report(rows, cost.load_pricing())
        (run_dir / "cost_report.md").write_text(ctext, encoding="utf-8")
        if csum.get("ai_inr_median") is not None:
            L += [f"**Cost:** median AI cost ₹{csum['ai_inr_median']} per call over {csum['priced_calls']} real calls"
                  + ("" if csum["verified_prices"] else " (UNVERIFIED prices)") + " – details in cost_report.md.", ""]
    except Exception as e:  # noqa: BLE001 – the eval report must not fail on the cost table
        L += [f"_Cost table not written: {e}_", ""]
    path = run_dir / "report.md"
    path.write_text("\n".join(L), encoding="utf-8")
    (run_dir / "summary.json").write_text(json.dumps({"meta": meta, "mock": any_mock, "overall": m,
                                                      "by_condition": by_cond}, indent=1))
    return path


def main() -> None:
    if "--latest" in sys.argv:
        runs = sorted(p for p in (HERE / "results").iterdir() if (p / "calls.jsonl").exists())
        if not runs:
            raise SystemExit("no runs in eval/results/")
        run_dir = runs[-1]
    elif len(sys.argv) > 1:
        run_dir = pathlib.Path(sys.argv[1])
    else:
        raise SystemExit(__doc__)
    print(write_report(run_dir).read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
