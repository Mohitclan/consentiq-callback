"""Seeded, risk-weighted, reproducible sampling of sales for call-backs.

Method (written into every sample record so an auditor can re-run it):
  weight = age_factor x product_factor x premium_factor x rm_factor
  key    = u ** (1 / weight),  u ~ Uniform(0,1) from random.Random(seed)      (Efraimidis-Spirakis)
  take the `size` largest keys. Same seed + same population -> same sample.
"""
from __future__ import annotations

import random
from typing import Any

AGE_BANDS = ((80, 4.0), (70, 3.0), (60, 2.0), (0, 1.0))
PRODUCT_FACTOR = {"ULIP": 1.5, "ANNUITY": 1.5, "MUTUAL_FUND": 1.0}
HIGH_PREMIUM_INR = 500_000
RISKY_RM_FLAG_RATE = 0.2


def risk_weight(sale: dict[str, Any], rm_rates: dict[str, float] | None = None) -> tuple[float, list[str]]:
    reasons: list[str] = []
    age_f = next(f for floor, f in AGE_BANDS if sale["age"] >= floor)
    if age_f > 1:
        reasons.append(f"age {sale['age']} (x{age_f})")
    prod_f = PRODUCT_FACTOR.get(sale["product_type"], 1.0)
    if prod_f > 1:
        reasons.append(f"{sale['product_type']} (x{prod_f})")
    prem_f = 1.5 if sale.get("premium_inr", 0) >= HIGH_PREMIUM_INR else 1.0
    if prem_f > 1:
        reasons.append("premium >= Rs 5 lakh (x1.5)")
    rm_rate = (rm_rates or {}).get(sale.get("rm_id"), 0.0)
    rm_f = 1.5 if rm_rate >= RISKY_RM_FLAG_RATE else 1.0
    if rm_f > 1:
        reasons.append(f"RM {sale['rm_id']} flag rate {rm_rate:.0%} (x1.5)")
    return round(age_f * prod_f * prem_f * rm_f, 4), reasons


def draw(population: list[dict[str, Any]], size: int, seed: int,
         rm_rates: dict[str, float] | None = None) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Return (selected rows sorted by weight desc, weights by policy_id)."""
    rng = random.Random(seed)
    pop = sorted(population, key=lambda r: r["policy_id"])  # order-independent of the input file
    weights: dict[str, float] = {}
    keyed = []
    for row in pop:
        w, _ = risk_weight(row, rm_rates)
        weights[row["policy_id"]] = w
        keyed.append((rng.random() ** (1.0 / w), row))
    keyed.sort(key=lambda kv: kv[0], reverse=True)
    chosen = [row for _, row in keyed[: max(0, size)]]
    chosen.sort(key=lambda r: (-weights[r["policy_id"]], r["policy_id"]))
    return chosen, weights
