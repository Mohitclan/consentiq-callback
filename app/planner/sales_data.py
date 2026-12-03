"""Read-only access to the bank's sales register (synthetic in this prototype)."""
from __future__ import annotations

import datetime as dt
import json
from typing import Any

from . import config

PRODUCT_TYPES = ("ULIP", "ANNUITY", "MUTUAL_FUND")
_ALIASES = {"MF": "MUTUAL_FUND", "MUTUAL FUND": "MUTUAL_FUND", "UNIT LINKED": "ULIP"}


def norm_product(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip().upper().replace("-", " ")
    v = _ALIASES.get(v, v).replace(" ", "_")
    if v not in PRODUCT_TYPES:
        raise ValueError(f"unknown product type {value!r}; use one of {PRODUCT_TYPES}")
    return v


def load_sales() -> list[dict[str, Any]]:
    data = json.loads(config.sales_path().read_text(encoding="utf-8"))
    rows = data["sales"] if isinstance(data, dict) else data
    return [dict(r) for r in rows]


def by_policy() -> dict[str, dict[str, Any]]:
    return {r["policy_id"]: r for r in load_sales()}


def _date(s: str | None) -> dt.date | None:
    return dt.date.fromisoformat(s) if s else None


def filter_sales(
    product_type: str | None = None,
    sold_from: str | None = None,
    sold_to: str | None = None,
    min_age: int | None = None,
    branch_id: str | None = None,
    rm_id: str | None = None,
) -> list[dict[str, Any]]:
    """Filter the register. Dates are ISO yyyy-mm-dd and inclusive."""
    pt = norm_product(product_type)
    d_from, d_to = _date(sold_from), _date(sold_to)
    out = []
    for r in load_sales():
        sold = dt.date.fromisoformat(r["sale_date"])
        if pt and r["product_type"] != pt:
            continue
        if d_from and sold < d_from:
            continue
        if d_to and sold > d_to:
            continue
        if min_age is not None and r["age"] < min_age:
            continue
        if branch_id and r["branch_id"] != branch_id:
            continue
        if rm_id and r["rm_id"] != rm_id:
            continue
        out.append(r)
    return sorted(out, key=lambda r: (r["sale_date"], r["policy_id"]))


def within_30_days(sale_date: str, today: dt.date) -> bool:
    """RBI para 85Y: feedback must be sought within 30 days of the sale."""
    return (today - dt.date.fromisoformat(sale_date)).days <= 30
