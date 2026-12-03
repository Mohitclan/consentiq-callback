"""RM/branch patterns, the half-yearly RBI para 85Y report draft, and per-case audit packs (JSON + PDF)."""
from __future__ import annotations

import datetime as dt
import json
from collections import Counter, defaultdict
from typing import Any

from . import case_store, config
from .contracts import FLAG_OUTCOMES, OUTCOMES
from .sales_data import by_policy, filter_sales

REACHED_EXCLUDE = ("UNREACHED", "REFUSED")


def rm_pattern(group_by: str = "rm", min_calls: int = 1) -> list[dict[str, Any]]:
    key = {"rm": "rm_id", "branch": "branch_id"}.get(group_by)
    if not key:
        raise ValueError("group_by must be 'rm' or 'branch'")
    sales = by_policy()
    stats: dict[str, dict[str, Any]] = defaultdict(lambda: {"calls": 0, "reached": 0, "flagged": 0,
                                                             "confirmed_disputes": 0, "rules": Counter()})
    for r in case_store.call_results():
        who = (sales.get(r["policy_id"]) or {}).get(key) or "unknown"
        s = stats[who]
        s["calls"] += 1
        if r["outcome"] not in REACHED_EXCLUDE:
            s["reached"] += 1
        if r["outcome"] in FLAG_OUTCOMES:
            s["flagged"] += 1
        p = r["payload"]
        if p.get("outcome") == "POSSIBLE_DISPUTE" and (p.get("post_call_check") or {}).get("agrees"):
            s["confirmed_disputes"] += 1
        s["rules"].update(p.get("rule_ids") or [])
    rows = []
    for who, s in stats.items():
        if s["calls"] < min_calls:
            continue
        rate = s["flagged"] / s["reached"] if s["reached"] else 0.0
        rows.append({group_by: who, "calls": s["calls"], "reached": s["reached"], "flagged": s["flagged"],
                     "confirmed_disputes": s["confirmed_disputes"], "flag_rate": round(rate, 3),
                     "top_rules": [r for r, _ in s["rules"].most_common(3)],
                     "coaching_signal": rate >= 0.3 and s["reached"] >= 2})
    return sorted(rows, key=lambda r: (-r["flag_rate"], -r["flagged"]))


def _period_results(start: dt.date, end: dt.date) -> list[dict[str, Any]]:
    out = []
    for r in case_store.call_results():
        day = dt.date.fromisoformat(r["received_at"][:10])
        if start <= day <= end:
            out.append(r)
    return out


def draft_report(period_start: str, period_end: str) -> dict[str, Any]:
    start, end = dt.date.fromisoformat(period_start), dt.date.fromisoformat(period_end)
    sold = filter_sales(sold_from=period_start, sold_to=period_end)
    results = _period_results(start, end)
    outcomes = Counter(r["outcome"] for r in results)
    policy_ids = {r["policy_id"] for r in results}
    cases = [c for c in case_store.list_cases() if c["policy_id"] in policy_ids]
    decisions = Counter(c["decision"] for c in cases if c["status"] == "decided")
    open_cases = sum(c["status"] != "decided" for c in cases)
    reached = sum(v for k, v in outcomes.items() if k not in REACHED_EXCLUDE)
    confirmed = sum(c["dispute_confirmed"] for c in cases)
    by_product = Counter(s["product_type"] for s in sold)
    campaigns = [c for c in case_store.list_campaigns() if start <= dt.date.fromisoformat(c["created_at"][:10]) <= end]
    rms = rm_pattern("rm")
    branches = rm_pattern("branch")

    def pct(n: int, d: int) -> str:
        return f"{n / d:.0%}" if d else "n/a"

    lines = [
        f"# Half-yearly report – post-sale customer feedback (RBI para 85Y)",
        f"**Period:** {period_start} to {period_end}  ",
        f"**Generated:** {case_store.now()} by ConsentIQ Callback Planner – **DRAFT for compliance sign-off**  ",
        "**Data:** SYNTHETIC prototype data – not a real bank's figures.",
        "",
        "## 1. Coverage",
        f"- Financial products sold in period: **{len(sold)}** ("
        + ", ".join(f"{k} {v}" for k, v in sorted(by_product.items())) + ")",
        f"- Callback campaigns run: **{len(campaigns)}**; customers called: **{len(results)}**; reached: **{reached}** "
        f"({pct(reached, len(results))})",
        "- Feedback sought by an AI voice agent operated by the service-quality team, independent of sales; "
        "every decision taken by a named officer outside sales.",
        "",
        "## 2. Outcomes",
        "| Outcome | Calls | Share |", "|---|---|---|",
        *[f"| {o} | {outcomes.get(o, 0)} | {pct(outcomes.get(o, 0), len(results))} |" for o in OUTCOMES],
        "",
        "## 3. Mis-selling indicators and actions (para 85Z)",
        f"- Cases opened for officer review: **{len(cases)}** (open: {open_cases})",
        f"- Disputes confirmed by both live capture and post-call check: **{confirmed}**",
        f"- Officer decisions: refund review **{decisions.get('refund_review', 0)}**, re-explanation call "
        f"**{decisions.get('re_explain_call', 0)}**, no action **{decisions.get('no_action', 0)}**",
        "- Refund amounts are settled by the bank's refund process after review; this system never approves refunds.",
        "",
        "## 4. RM and branch patterns (coaching signals)",
        "| RM | Reached | Flagged | Flag rate | Top rules | Coaching |", "|---|---|---|---|---|---|",
        *[f"| {r['rm']} | {r['reached']} | {r['flagged']} | {r['flag_rate']:.0%} | {', '.join(r['top_rules']) or '-'} | "
          f"{'yes' if r['coaching_signal'] else '-'} |" for r in rms],
        "",
        "| Branch | Reached | Flagged | Flag rate |", "|---|---|---|---|",
        *[f"| {b['branch']} | {b['reached']} | {b['flagged']} | {b['flag_rate']:.0%} |" for b in branches],
        "",
        "## 5. Method",
        "- Sample: seeded risk-weighted draw (age, product, premium, RM history); seed and weights stored per sample "
        "so the draw can be re-run by audit.",
        "- Disputes are counted only when the live call capture and an independent post-call Gemini Flash pass agree.",
        "- Customers were told they were speaking to an AI from the bank; no account numbers, OTPs or codes were asked.",
        "",
        "## 6. Campaigns",
        "| Campaign | Name | Sample | Status | Created |", "|---|---|---|---|---|",
        *[f"| {c['campaign_id']} | {c['name']} | {c['sample_id']} | {c['status']} | {c['created_at']} |" for c in campaigns],
    ]
    path = config.out_dir() / "reports" / f"half_yearly_{period_start}_{period_end}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"path": str(path), "sold": len(sold), "called": len(results), "reached": reached,
            "outcomes": dict(outcomes), "cases": len(cases), "open_cases": open_cases,
            "confirmed_disputes": confirmed, "decisions": dict(decisions)}


def _latin1(s: Any) -> str:
    return str(s).replace("₹", "Rs ").replace("–", "-").encode("latin-1", "replace").decode("latin-1")


def _rule_evidence(policy_id: str, beliefs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """WP2 rules engine with the fact-sheet evidence behind each fired rule (empty if WP2 is absent)."""
    try:
        from app.tools.rules import explain
        return explain(policy_id, beliefs)
    except (ImportError, KeyError):
        return []


def audit_pack(case_id: str) -> dict[str, Any]:
    from .officer import case_evidence  # local import: officer imports sales/case_store only
    case = case_store.get_case(case_id)
    if not case:
        raise ValueError(f"no case {case_id}")
    ev = case_evidence(case)
    campaign = case_store.get_campaign(case["campaign_id"]) or {}
    sample = case_store.get_sample(campaign.get("sample_id", "")) or {}
    pack = {
        "case_id": case_id,
        "generated_at": case_store.now(),
        "synthetic_data": True,
        "policy": ev["policy"],
        "call": ev["call"],
        "case": {k: case.get(k) for k in ("outcome", "rule_ids", "quotes", "status", "dispute_confirmed", "reviewer",
                                          "decision", "decision_note", "approver", "decided_at")},
        "campaign": {k: campaign.get(k) for k in ("campaign_id", "name", "created_by", "created_at", "a2a_task_id")},
        "sample": {k: sample.get(k) for k in ("sample_id", "seed", "filters", "population_size", "sample_size")},
        "sample_weight": (sample.get("weights") or {}).get(case["policy_id"]),
        "audit_trail": case_store.audit_trail(case_id),
        "rules": _rule_evidence(case["policy_id"], (ev["call"] or {}).get("beliefs") or []),
    }
    folder = config.out_dir() / "audit"
    folder.mkdir(parents=True, exist_ok=True)
    jpath = folder / f"{case_id}.json"
    jpath.write_text(json.dumps(pack, indent=2, ensure_ascii=False), encoding="utf-8")

    from fpdf import FPDF
    pdf = FPDF()
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    w = pdf.epw

    def h(text: str) -> None:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(w, 8, _latin1(text), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)

    def line(label: str, value: Any) -> None:
        pdf.multi_cell(w, 6, _latin1(f"{label}: {value if value not in (None, '') else '-'}"),
                       new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(w, 10, _latin1(f"ConsentIQ audit pack - {case_id}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "I", 9)
    pdf.cell(w, 6, _latin1(f"Generated {pack['generated_at']} - SYNTHETIC prototype data"), new_x="LMARGIN", new_y="NEXT")
    h("Policy")
    for k, v in ev["policy"].items():
        line(k, v)
    h("Call (RBI para 85Y feedback)")
    c = ev["call"]
    line("outcome", c.get("outcome"))
    line("language", c.get("language"))
    line("rules fired", ", ".join(c.get("rule_ids") or []) or "-")
    line("post-call check", json.dumps(c.get("post_call_check"), ensure_ascii=False))
    for q in c.get("quotes") or []:
        line("customer said", f'"{q}"')
    for b in c.get("beliefs") or []:
        line("belief", f"{b.get('slot')} = {b.get('value')}")
    h("Decision")
    for k in ("status", "dispute_confirmed", "reviewer", "decision", "decision_note", "approver", "decided_at"):
        line(k, pack["case"][k])
    h("Sampling and campaign")
    line("campaign", f"{pack['campaign'].get('campaign_id')} '{pack['campaign'].get('name')}' "
                     f"by {pack['campaign'].get('created_by')}")
    line("sample", f"{pack['sample'].get('sample_id')} seed={pack['sample'].get('seed')} "
                   f"weight={pack['sample_weight']} filters={json.dumps(pack['sample'].get('filters'))}")
    h("Audit trail")
    for e in pack["audit_trail"]:
        line(e["ts"], f"{e['actor']} {e['action']} {json.dumps(e['detail'], ensure_ascii=False)}")
    ppath = folder / f"{case_id}.pdf"
    pdf.output(str(ppath))
    return {"json": str(jpath), "pdf": str(ppath), "case_id": case_id, "status": case["status"]}
