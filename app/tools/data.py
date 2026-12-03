"""WP2 seed data access: sales register, policy records, versioned fact sheets (all SYNTHETIC)."""
from __future__ import annotations

import datetime as dt
import functools
import json
import os
import pathlib
from typing import Any

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"


def today() -> dt.date:
    """CONSENTIQ_TODAY=yyyy-mm-dd pins 'today' (same switch as the planner) for repeatable demos/tests."""
    v = os.environ.get("CONSENTIQ_TODAY")
    return dt.date.fromisoformat(v) if v else dt.date.today()


@functools.lru_cache(maxsize=None)
def _load(name: str) -> dict[str, Any]:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def sales() -> dict[str, dict[str, Any]]:
    from app.planner.sales_data import by_policy  # honours CONSENTIQ_SALES; defaults to app/data/sales.json

    return by_policy()


def policy(policy_id: str) -> dict[str, Any]:
    p = next((p for p in _load("policies.json")["policies"] if p["policy_id"] == policy_id), None)
    sale = sales().get(policy_id)
    if not sale:
        raise KeyError(f"unknown policy_id {policy_id}")
    return {**sale, **(p or {})}


def fact_sheet(product_code: str) -> dict[str, Any]:
    return _load("fact_sheets.json")["fact_sheets"][product_code]


def code_for(record: dict[str, Any]) -> str:
    if record.get("product_code"):
        return record["product_code"]
    for code, fs in _load("fact_sheets.json")["fact_sheets"].items():
        if fs["product_name"] == record.get("product_name") or fs["product_type"] == record.get("product_type"):
            return code
    raise KeyError(f"no fact sheet for {record.get('product_name')}")
