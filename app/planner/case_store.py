"""SQLite store for samples, campaigns, per-call results, cases and the audit log.

One file (var/consentiq.db by default) shared by the planner agent and the A2A push receiver.
Swap for Firestore later; every function here is the only place SQL lives.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import uuid
from contextlib import contextmanager
from typing import Any, Iterator

from . import config
from .contracts import FLAG_OUTCOMES, dispute_confirmed

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
  sample_id TEXT PRIMARY KEY, created_at TEXT, filters_json TEXT, seed INTEGER,
  population_size INTEGER, sample_size INTEGER, weights_json TEXT, selected_json TEXT);
CREATE TABLE IF NOT EXISTS campaigns (
  campaign_id TEXT PRIMARY KEY, sample_id TEXT, name TEXT, created_at TEXT, created_by TEXT,
  status TEXT, a2a_task_id TEXT, push_token TEXT, voice_agent_url TEXT, error TEXT, completed_at TEXT);
CREATE TABLE IF NOT EXISTS call_results (
  campaign_id TEXT, policy_id TEXT, received_at TEXT, outcome TEXT, payload_json TEXT,
  PRIMARY KEY (campaign_id, policy_id));
CREATE TABLE IF NOT EXISTS cases (
  case_id TEXT PRIMARY KEY, campaign_id TEXT, policy_id TEXT, outcome TEXT, rule_ids_json TEXT,
  quotes_json TEXT, status TEXT, dispute_confirmed INTEGER, priority INTEGER, rm_id TEXT, branch_id TEXT,
  product_type TEXT, reviewer TEXT, decision TEXT, decision_note TEXT, approver TEXT, decided_at TEXT,
  created_at TEXT, UNIQUE (campaign_id, policy_id));
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, action TEXT, ref TEXT, detail_json TEXT);
"""


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    path = config.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _row(r: sqlite3.Row | None) -> dict[str, Any] | None:
    if r is None:
        return None
    d = dict(r)
    for k in list(d):
        if k.endswith("_json"):
            d[k[:-5]] = json.loads(d.pop(k) or "null")
    if "dispute_confirmed" in d:
        d["dispute_confirmed"] = bool(d["dispute_confirmed"])
    return d


def log(con: sqlite3.Connection, actor: str, action: str, ref: str, detail: dict[str, Any] | None = None) -> None:
    con.execute("INSERT INTO audit_log (ts, actor, action, ref, detail_json) VALUES (?,?,?,?,?)",
                (now(), actor, action, ref, json.dumps(detail or {}, ensure_ascii=False)))


# ---------- samples ----------
def save_sample(filters: dict, seed: int, population: int, weights: dict[str, float], selected: list[str]) -> str:
    sample_id = "SMP-" + uuid.uuid4().hex[:8].upper()
    with connect() as con:
        con.execute("INSERT INTO samples VALUES (?,?,?,?,?,?,?,?)",
                    (sample_id, now(), json.dumps(filters), seed, population, len(selected),
                     json.dumps(weights), json.dumps(selected)))
        log(con, "planner", "draw_sample", sample_id, {"seed": seed, "filters": filters, "selected": selected})
    return sample_id


def get_sample(sample_id: str) -> dict[str, Any] | None:
    with connect() as con:
        return _row(con.execute("SELECT * FROM samples WHERE sample_id=?", (sample_id,)).fetchone())


# ---------- campaigns ----------
def create_campaign(sample_id: str, name: str, created_by: str, voice_agent_url: str) -> dict[str, Any]:
    campaign_id = "CMP-" + uuid.uuid4().hex[:8].upper()
    token = uuid.uuid4().hex
    with connect() as con:
        con.execute("INSERT INTO campaigns (campaign_id, sample_id, name, created_at, created_by, status, push_token,"
                    " voice_agent_url) VALUES (?,?,?,?,?,?,?,?)",
                    (campaign_id, sample_id, name, now(), created_by, "created", token, voice_agent_url))
        log(con, created_by, "create_campaign", campaign_id, {"sample_id": sample_id, "name": name})
    return {"campaign_id": campaign_id, "push_token": token}


def update_campaign(campaign_id: str, **fields: Any) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    with connect() as con:
        con.execute(f"UPDATE campaigns SET {cols} WHERE campaign_id=?", (*fields.values(), campaign_id))
        log(con, "planner", "update_campaign", campaign_id, fields)


def get_campaign(campaign_id: str) -> dict[str, Any] | None:
    with connect() as con:
        return _row(con.execute("SELECT * FROM campaigns WHERE campaign_id=?", (campaign_id,)).fetchone())


def campaign_by_token(token: str) -> dict[str, Any] | None:
    with connect() as con:
        return _row(con.execute("SELECT * FROM campaigns WHERE push_token=?", (token,)).fetchone())


def list_campaigns() -> list[dict[str, Any]]:
    with connect() as con:
        return [_row(r) for r in con.execute("SELECT * FROM campaigns ORDER BY created_at DESC")]


# ---------- call results + cases ----------
def _priority(result: dict[str, Any]) -> int:
    if dispute_confirmed(result):
        return 1
    if result["outcome"] in ("HUMAN_REVIEW", "POSSIBLE_DISPUTE"):
        return 2
    return 3


def ingest_call_result(campaign_id: str, result: dict[str, Any], sale: dict[str, Any] | None) -> dict[str, Any]:
    """Store one normalised per-call result; open a case if the outcome needs an officer. Idempotent."""
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO call_results VALUES (?,?,?,?,?)",
                    (campaign_id, result["policy_id"], now(), result["outcome"],
                     json.dumps(result, ensure_ascii=False)))
        case = None
        if result["outcome"] in FLAG_OUTCOMES:
            existing = con.execute("SELECT case_id FROM cases WHERE campaign_id=? AND policy_id=?",
                                   (campaign_id, result["policy_id"])).fetchone()
            case_id = existing["case_id"] if existing else "CASE-" + uuid.uuid4().hex[:8].upper()
            if not existing:
                sale = sale or {}
                con.execute(
                    "INSERT INTO cases (case_id, campaign_id, policy_id, outcome, rule_ids_json, quotes_json, status,"
                    " dispute_confirmed, priority, rm_id, branch_id, product_type, created_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (case_id, campaign_id, result["policy_id"], result["outcome"], json.dumps(result["rule_ids"]),
                     json.dumps(result["quotes"], ensure_ascii=False), "flagged", int(dispute_confirmed(result)),
                     _priority(result), sale.get("rm_id"), sale.get("branch_id"), sale.get("product_type"), now()))
                log(con, "push_receiver", "open_case", case_id,
                    {"policy_id": result["policy_id"], "outcome": result["outcome"], "rule_ids": result["rule_ids"]})
            case = {"case_id": case_id}
        log(con, "push_receiver", "call_result", f"{campaign_id}/{result['policy_id']}", {"outcome": result["outcome"]})
    return {"stored": True, "case": case}


def call_results(campaign_id: str | None = None) -> list[dict[str, Any]]:
    with connect() as con:
        q, args = "SELECT * FROM call_results", ()
        if campaign_id:
            q, args = q + " WHERE campaign_id=?", (campaign_id,)
        return [_row(r) for r in con.execute(q + " ORDER BY received_at", args)]


def get_call_result(campaign_id: str, policy_id: str) -> dict[str, Any] | None:
    with connect() as con:
        return _row(con.execute("SELECT * FROM call_results WHERE campaign_id=? AND policy_id=?",
                                (campaign_id, policy_id)).fetchone())


def list_cases(campaign_id: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
    q, args = "SELECT * FROM cases WHERE 1=1", []
    if campaign_id:
        q += " AND campaign_id=?"
        args.append(campaign_id)
    if status:
        q += " AND status=?"
        args.append(status)
    with connect() as con:
        return [_row(r) for r in con.execute(q + " ORDER BY priority, created_at", args)]


def get_case(case_id: str) -> dict[str, Any] | None:
    with connect() as con:
        return _row(con.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone())


def set_case(case_id: str, actor: str, action: str, **fields: Any) -> None:
    cols = ", ".join(f"{k}=?" for k in fields)
    with connect() as con:
        con.execute(f"UPDATE cases SET {cols} WHERE case_id=?", (*fields.values(), case_id))
        log(con, actor, action, case_id, fields)


def audit_trail(ref_prefix: str) -> list[dict[str, Any]]:
    with connect() as con:
        return [_row(r) for r in con.execute("SELECT * FROM audit_log WHERE ref LIKE ? ORDER BY id",
                                             (ref_prefix + "%",))]


def rm_flag_rates() -> dict[str, float]:
    """Share of reached calls per RM that opened a case – used to up-weight risky RMs in the next sample."""
    reached: dict[str, int] = {}
    flagged: dict[str, int] = {}
    from .sales_data import by_policy
    sales = by_policy()
    for r in call_results():
        rm = (sales.get(r["policy_id"]) or {}).get("rm_id")
        if not rm or r["outcome"] in ("UNREACHED", "REFUSED"):
            continue
        reached[rm] = reached.get(rm, 0) + 1
        flagged[rm] = flagged.get(rm, 0) + (r["outcome"] in FLAG_OUTCOMES)
    return {rm: flagged[rm] / reached[rm] for rm in reached}


# ------------------------------------------------------------------ shared store over HTTPS (cloud deployment)
# In the cloud the planner (Agent Runtime) and the voice agent + push receiver (Cloud Run) run in different places.
# The Cloud Run service owns the database and serves these functions at POST /store/<name> (store_routes()); the
# planner sets CONSENTIQ_STORE_URL + CONSENTIQ_STORE_TOKEN and every call below goes there instead of local SQLite.
# Production would use Firestore / Cloud SQL behind the same function names.
PUBLIC = ("save_sample", "get_sample", "create_campaign", "update_campaign", "get_campaign", "campaign_by_token",
          "list_campaigns", "ingest_call_result", "call_results", "get_call_result", "list_cases", "get_case",
          "set_case", "audit_trail", "rm_flag_rates")
_LOCAL = {name: globals()[name] for name in PUBLIC}


def remote_url() -> str | None:
    import os

    return (os.environ.get("CONSENTIQ_STORE_URL") or "").rstrip("/") or None


def _remote_call(name: str, *args: Any, **kwargs: Any) -> Any:
    import os

    import httpx

    r = httpx.post(f"{remote_url()}/store/{name}", json={"args": list(args), "kwargs": kwargs}, timeout=30,
                   headers={"Authorization": f"Bearer {os.environ.get('CONSENTIQ_STORE_TOKEN', '')}"})
    if r.status_code != 200:
        raise RuntimeError(f"store {name} failed: HTTP {r.status_code} {r.text[:200]}")
    return r.json()["result"]


def _dispatch(name: str):
    local = _LOCAL[name]

    def call(*args: Any, **kwargs: Any) -> Any:
        return _remote_call(name, *args, **kwargs) if remote_url() else local(*args, **kwargs)

    call.__name__, call.__doc__ = name, local.__doc__
    return call


for _name in PUBLIC:
    globals()[_name] = _dispatch(_name)


def store_routes() -> list:
    """Starlette routes for the shared store. Disabled (404) unless CONSENTIQ_STORE_TOKEN is set on the server."""
    import hmac
    import os

    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def handle(request: Request) -> JSONResponse:
        token = os.environ.get("CONSENTIQ_STORE_TOKEN")
        if not token:
            return JSONResponse({"error": "store API disabled"}, status_code=404)
        given = request.headers.get("authorization", "").removeprefix("Bearer ")
        if not hmac.compare_digest(given, token):
            return JSONResponse({"error": "unauthorised"}, status_code=401)
        name = request.path_params["name"]
        if name not in _LOCAL:
            return JSONResponse({"error": f"unknown function {name}"}, status_code=404)
        body = await request.json()
        try:
            result = _LOCAL[name](*body.get("args", []), **body.get("kwargs", {}))
        except (ValueError, KeyError, TypeError) as e:
            return JSONResponse({"error": f"{type(e).__name__}: {e}"}, status_code=400)
        return JSONResponse({"result": result})

    return [Route("/store/{name}", handle, methods=["POST"])]
