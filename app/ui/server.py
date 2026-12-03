"""WP4 web UI + browser call bridge.

    python -m app.ui.server            # http://127.0.0.1:8080   (UI_PORT / UI_HOST to change)

Serves the call screen, case panel and latency panel (static/), a read-only JSON API over the WP3 case store,
and the /ws/call WebSocket bridge (protocol in PROTOCOL.md). Finished web calls are stored in the case store under
campaign WEB-CALLS (validated with the shared contract), so a flagged call shows up as a case for the officer.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import pathlib
import time
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from app.planner import case_store, config
from app.planner.push_receiver import ingest_results
from app.planner.sales_data import by_policy, load_sales

from .backends import BACKENDS, available_backends
from .standin_agent import new_call

log = logging.getLogger("ui")
STATIC = pathlib.Path(__file__).resolve().parent / "static"
WEB_CAMPAIGN = "WEB-CALLS"
# WP1: hooks that may claim a finished call (e.g. a call that belongs to an A2A campaign; the planner then gets it
# over A2A push instead of the WEB-CALLS campaign). A hook returns a dict to claim the call, or None.
CALL_HOOKS: list[Any] = []


def default_backend() -> str:
    want = os.environ.get("CALL_BACKEND", "auto")
    if want in BACKENDS:
        return want
    avail = available_backends()
    return next((b for b in ("adk_live", "gemini_live") if avail.get(b)), "mock")


def _j(s: str | None, default: Any) -> Any:
    try:
        return json.loads(s) if s else default
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ REST (read-only; decisions stay in the planner)
async def api_config(_: Request) -> JSONResponse:
    return JSONResponse({"backends": available_backends(), "default_backend": default_backend(),
                         "silence_ms": int(os.environ.get("SILENCE_MS", "1200")), "synthetic_data": True})


async def api_policies(_: Request) -> JSONResponse:
    rows = [{k: s.get(k) for k in ("policy_id", "customer_name", "age", "product_type", "product_name",
                                   "premium_inr", "sale_date", "language")} for s in load_sales()]
    return JSONResponse({"policies": sorted(rows, key=lambda r: -r["age"])})


def _case_view(c: dict[str, Any]) -> dict[str, Any]:
    sale = by_policy().get(c["policy_id"], {})
    return {**c, "customer_name": sale.get("customer_name"), "age": sale.get("age"),
            "product_name": sale.get("product_name"), "premium_inr": sale.get("premium_inr")}


async def api_cases(request: Request) -> JSONResponse:
    cases = [_case_view(c) for c in case_store.list_cases(status=request.query_params.get("status") or None)]
    return JSONResponse({"cases": cases})


async def api_case(request: Request) -> JSONResponse:
    c = case_store.get_case(request.path_params["case_id"])
    if not c:
        return JSONResponse({"error": "no such case"}, status_code=404)
    view = _case_view(dict(c))
    call = case_store.get_call_result(c["campaign_id"], c["policy_id"])
    view["call"] = call["payload"] if call else None
    view["audit_trail"] = case_store.audit_trail(c["case_id"])
    return JSONResponse(view)


async def api_calls(request: Request) -> JSONResponse:
    limit = int(request.query_params.get("limit", "50"))
    rows = []
    for r in case_store.call_results()[-limit:]:
        res = r.get("payload") or {}
        rows.append({"campaign_id": r["campaign_id"], "policy_id": r["policy_id"], "received_at": r["received_at"],
                     "outcome": r["outcome"], "latency_ms": res.get("latency_ms", []),
                     "tokens_in": res.get("tokens_in"), "tokens_out": res.get("tokens_out")})
    # Raw per-call files keep the fields the contract drops (backend, mock, client latency).
    web = sorted((config.out_dir() / "calls").glob("*.json"))[-limit:] if (config.out_dir() / "calls").exists() else []
    return JSONResponse({"calls": rows[::-1], "web_calls": [_j(p.read_text(encoding="utf-8"), {}) for p in web][::-1]})


async def api_campaigns(_: Request) -> JSONResponse:
    out = []
    for c in case_store.list_campaigns():
        res = case_store.call_results(c["campaign_id"])
        out.append({k: c.get(k) for k in ("campaign_id", "name", "status", "created_at", "created_by")} |
                   {"finished": len(res)})
    return JSONResponse({"campaigns": out})


async def index(_: Request) -> FileResponse:
    """Simple guided call page (default)."""
    return FileResponse(STATIC / "simple.html")


async def console(_: Request) -> FileResponse:
    """Detailed console for bank staff and the demo video: latency, tools, ledger, pacing slider."""
    return FileResponse(STATIC / "index.html")


# ------------------------------------------------------------------ WebSocket call bridge
def save_web_call(result: dict[str, Any], client_latency_ms: list[int] | None = None) -> dict[str, Any]:
    """Persist the raw result (var/calls/) and ingest the contract part into the case store."""
    out_dir = config.out_dir() / "calls"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    raw = {**result, "client_latency_ms": client_latency_ms or [], "saved_at": stamp}
    (out_dir / f"{stamp}_{result['policy_id']}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1),
                                                                encoding="utf-8")
    for hook in CALL_HOOKS:
        claimed = hook(result)
        if claimed is not None:
            return claimed
    if os.environ.get("UI_INGEST", "1") == "1":
        return ingest_results(WEB_CAMPAIGN, [result])
    return {"stored": 0}


async def ws_call(ws: WebSocket) -> None:
    await ws.accept()
    send_lock = asyncio.Lock()

    async def send_json(obj: dict[str, Any]) -> None:
        async with send_lock:
            await ws.send_text(json.dumps(obj, ensure_ascii=False))

    async def send_audio(pcm: bytes) -> None:
        async with send_lock:
            await ws.send_bytes(pcm)

    try:
        start = json.loads(await ws.receive_text())
        if start.get("type") != "start":
            raise ValueError("first message must be {type:'start', policy_id}")
        call = new_call(str(start.get("policy_id")))
        name = start.get("backend") or default_backend()
        if name not in BACKENDS or not available_backends().get(name):
            raise ValueError(f"backend {name!r} not available (gemini_live needs GEMINI_API_KEY or Vertex AI settings in .env)")
        silence = int(start.get("silence_ms") or os.environ.get("SILENCE_MS", "1200"))
        backend = BACKENDS[name](call, send_json, send_audio, silence_ms=silence)
    except (ValueError, KeyError, json.JSONDecodeError) as e:
        await ws.send_text(json.dumps({"type": "error", "message": str(e)}))
        await ws.close()
        return

    s = call.sale
    await send_json({"type": "ready", "backend": backend.name, "mock": backend.mock, "silence_ms": silence,
                     "policy": {k: s.get(k) for k in ("policy_id", "customer_name", "age", "product_type",
                                                      "product_name", "language", "sale_date")}})
    inbox: asyncio.Queue = asyncio.Queue()
    client_latency: list[int] = []

    async def reader() -> None:
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes") is not None:
                    await inbox.put(msg["bytes"])
                elif msg.get("text"):
                    obj = json.loads(msg["text"])
                    if obj.get("type") == "client_latency":
                        client_latency[:] = [int(x) for x in obj.get("latency_ms", [])]
                    else:
                        await inbox.put(obj)
                        if obj.get("type") == "hangup":
                            break
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            await inbox.put(None)

    rtask = asyncio.create_task(reader())
    try:
        result = await backend.run(inbox)
        stored = save_web_call(result, client_latency)
        await send_json({"type": "result", "result": result, "case": (stored.get("cases") or [None])[0],
                         "rejected": stored.get("rejected")})
    except Exception as e:  # noqa: BLE001 – report to the caller, keep the server up
        log.exception("call failed")
        try:
            await send_json({"type": "error", "message": f"{type(e).__name__}: {e}"[:400]})
        except Exception:  # noqa: BLE001
            pass
    finally:
        rtask.cancel()
        try:
            await ws.close()
        except Exception:  # noqa: BLE001
            pass


class RevalidatingStatic(StaticFiles):
    """Browsers keep ES modules hard-cached; make them revalidate (ETag) so a git pull shows up on reload."""

    def file_response(self, *args: Any, **kwargs: Any):
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


def build_app() -> Starlette:
    return Starlette(routes=[
        Route("/", index),
        Route("/console", console),
        Route("/api/config", api_config),
        Route("/api/policies", api_policies),
        Route("/api/cases", api_cases),
        Route("/api/cases/{case_id}", api_case),
        Route("/api/calls", api_calls),
        Route("/api/campaigns", api_campaigns),
        WebSocketRoute("/ws/call", ws_call),
        Mount("/static", RevalidatingStatic(directory=STATIC), name="static"),
    ])


app = build_app()


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    host, port = os.environ.get("UI_HOST", "127.0.0.1"), int(os.environ.get("UI_PORT") or os.environ.get("PORT") or "8080")
    print(f"ConsentIQ call screen: http://{host}:{port}   (backend: {default_backend()})")
    uvicorn.run(app, host=host, port=port, ws_max_size=2 ** 22)


if __name__ == "__main__":
    main()
