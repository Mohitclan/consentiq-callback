"""A2A push-notification receiver: voice agent -> case store.

The voice agent POSTs every task event (StreamResponse JSON) here with header X-A2A-Notification-Token.
  artifactUpdate -> one finished call -> validate contract -> store result -> open a case if flagged
  statusUpdate   -> campaign state (completed / failed)
Run:  python -m app.planner.push_receiver            (port 8002, override with PUSH_RECEIVER_PORT)
"""
from __future__ import annotations

import logging
import os
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route

from . import case_store
from .contracts import ContractError, normalise_call_result
from .sales_data import by_policy

log = logging.getLogger("push_receiver")
TERMINAL = {"TASK_STATE_COMPLETED": "completed", "TASK_STATE_FAILED": "failed",
            "TASK_STATE_CANCELED": "canceled", "TASK_STATE_REJECTED": "rejected"}


def _data_parts(parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [p["data"] for p in parts or [] if isinstance(p.get("data"), dict)]


def ingest_results(campaign_id: str, results: list[dict[str, Any]]) -> dict[str, Any]:
    """Shared by push (here) and pull (campaign_status fallback)."""
    sales = by_policy()
    stored, rejected, cases = 0, [], []
    for raw in results:
        try:
            res = normalise_call_result(raw)
        except ContractError as e:
            rejected.append({"policy_id": raw.get("policy_id") if isinstance(raw, dict) else None, "error": str(e)})
            continue
        out = case_store.ingest_call_result(campaign_id, res, sales.get(res["policy_id"]))
        stored += 1
        if out["case"]:
            cases.append(out["case"]["case_id"])
    return {"stored": stored, "rejected": rejected, "cases": cases}


def handle_event(campaign: dict[str, Any], event: dict[str, Any]) -> dict[str, Any]:
    cid = campaign["campaign_id"]
    if "artifactUpdate" in event:
        art = event["artifactUpdate"].get("artifact", {})
        return ingest_results(cid, _data_parts(art.get("parts", [])))
    if "statusUpdate" in event:
        state = event["statusUpdate"].get("status", {}).get("state", "")
        if state in TERMINAL:
            case_store.update_campaign(cid, status=TERMINAL[state], completed_at=case_store.now())
        elif state == "TASK_STATE_WORKING" and campaign["status"] in ("created", "submitted"):
            case_store.update_campaign(cid, status="calling")
        return {"state": state}
    if "task" in event:
        task = event["task"]
        results = [d for a in task.get("artifacts", []) for d in _data_parts(a.get("parts", []))]
        out = ingest_results(cid, results) if results else {}
        state = task.get("status", {}).get("state", "")
        if state in TERMINAL:
            case_store.update_campaign(cid, status=TERMINAL[state], completed_at=case_store.now())
        return {"state": state, **out}
    return {"ignored": list(event)}


async def push(request: Request):
    token = request.headers.get("X-A2A-Notification-Token", "")
    campaign = case_store.campaign_by_token(token) if token else None
    if not campaign:
        return JSONResponse({"error": "unknown or missing notification token"}, status_code=401)
    try:
        event = await request.json()
    except ValueError:
        return JSONResponse({"error": "body must be JSON"}, status_code=400)
    out = handle_event(campaign, event)
    log.info("campaign %s: %s", campaign["campaign_id"], out)
    return JSONResponse({"ok": True, **out})


async def validate(request: Request):
    # Some A2A servers verify the URL with GET ?validationToken=... before pushing.
    token = request.query_params.get("validationToken")
    return PlainTextResponse(token or "", status_code=200 if token else 400)


async def health(_: Request):
    return JSONResponse({"ok": True})


app = Starlette(routes=[
    Route("/a2a/push", push, methods=["POST"]),
    Route("/a2a/push", validate, methods=["GET"]),
    Route("/healthz", health, methods=["GET"]),
])


def main() -> None:
    import uvicorn
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    uvicorn.run(app, host=os.environ.get("PUSH_RECEIVER_HOST", "127.0.0.1"),
                port=int(os.environ.get("PUSH_RECEIVER_PORT", "8002")))


if __name__ == "__main__":
    main()
