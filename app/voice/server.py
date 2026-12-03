"""WP1 Callback Voice Agent – one process for the demo and for Cloud Run:

    python -m app.voice.server          # http://127.0.0.1:8001  (VOICE_HOST / VOICE_PORT or PORT)

  /                              call screen (WP4 UI) – pick a customer, talk to the agent in the browser
  /ws/call                       browser/simulator call bridge (app/ui/PROTOCOL.md), backend adk_live by default
  /.well-known/agent-card.json   A2A agent card (push notifications)
  /a2a                           A2A JSON-RPC: planner sends {campaign_id, policy_ids[]}; one artifact per call
  /api/queue                     campaign calls waiting for a customer
  /a2a/push, /healthz            the planner's push receiver (so one Cloud Run service is enough)
  /store/<fn>                    shared case store for the planner on Agent Runtime (needs CONSENTIQ_STORE_TOKEN)

How a campaign call reaches a "customer" (VOICE_CHANNEL):
  auto (default) – a simulated customer (eval/personas.json voice clips) where the policy has a persona;
                   policies without a persona come back UNREACHED (no telephony in the prototype).
  sim            – same as auto.
  web            – wait for a person to take the call on the call screen (VOICE_WEB_WAIT_S, default 600 s);
                   the queued customers are listed under /api/queue.
Calls run with VOICE_BACKEND (default adk_live when credentials exist, else mock – results then say mock).
No phone numbers and no audio ever leave this process; artifacts follow app/planner/contracts.py.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import pathlib
import sys
import time
from typing import Any

import httpx
from a2a.helpers import get_data_parts, new_data_part, new_task_from_user_message, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import (BasePushNotificationSender, InMemoryPushNotificationConfigStore, InMemoryTaskStore,
                              TaskUpdater)
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, TaskState
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.planner.contracts import CALL_RESULT_FIELDS, CALL_RESULT_OPTIONAL
from app.ui import server as ui
from app.ui.backends import available_backends

from . import settings
from .campaigns import QUEUE

log = logging.getLogger("voice")
ROOT = pathlib.Path(__file__).resolve().parents[2]
HOST = os.environ.get("VOICE_HOST", "127.0.0.1")
PORT = int(os.environ.get("VOICE_PORT") or os.environ.get("PORT") or "8001")
EXTRA_FIELDS = ("backend", "mock", "model", "channel", "ended", "interruptions", "persona")


def campaign_backend() -> str:
    want = os.environ.get("VOICE_BACKEND", "auto")
    if want != "auto":
        return want
    return "adk_live" if available_backends().get("adk_live") else "mock"


def personas_by_policy() -> dict[str, dict[str, Any]]:
    spec = json.loads((ROOT / "eval" / "personas.json").read_text(encoding="utf-8"))
    return {p["policy_id"]: p for p in spec["personas"]}


def artifact(result: dict[str, Any], channel: str) -> dict[str, Any]:
    """Contract fields + optional extras only (no transcript, no audio, no phone number)."""
    keep = (*CALL_RESULT_FIELDS, *CALL_RESULT_OPTIONAL, *EXTRA_FIELDS)
    out = {k: result[k] for k in keep if k in result}
    out["channel"] = channel
    return out


def unreached(policy_id: str, channel: str, why: str) -> dict[str, Any]:
    return {"policy_id": policy_id, "outcome": "UNREACHED", "beliefs": [], "quotes": [], "rule_ids": [],
            "latency_ms": [], "tokens_in": 0, "tokens_out": 0, "channel": channel, "ended": why,
            "backend": campaign_backend(), "mock": campaign_backend() == "mock"}


async def simulated_customer(persona: dict[str, Any], backend: str, url: str) -> None:
    """Dial our own bridge as the persona (same code path as a browser call)."""
    sys.path.insert(0, str(ROOT / "eval"))
    import simulator  # eval/simulator.py

    spec = simulator.load_personas()
    args = argparse.Namespace(backend=backend, persona_mode="clips",
                              silence_ms=int(os.environ.get("SILENCE_MS", "1200")),
                              max_call_s=float(os.environ.get("MAX_CALL_S", "420")))
    await simulator.CallRun(persona, spec["fillers"], os.environ.get("VOICE_SIM_CONDITION", "clean"), args,
                            seed=7).run(url)


class VoiceExecutor(AgentExecutor):
    def __init__(self, bridge_url: str) -> None:
        self.bridge_url = bridge_url

    async def call_one(self, campaign_id: str, pid: str, updater: TaskUpdater) -> dict[str, Any]:
        channel = os.environ.get("VOICE_CHANNEL", "auto")
        backend = campaign_backend()
        if channel in ("auto", "sim"):
            persona = personas_by_policy().get(pid)
            if not persona:
                return unreached(pid, "sim", "no simulated customer for this policy")
            fut = QUEUE.expect(campaign_id, pid)
            caller = asyncio.create_task(simulated_customer(persona, backend, self.bridge_url))
            try:
                res = await asyncio.wait_for(fut, timeout=float(os.environ.get("MAX_CALL_S", "420")) + 30)
                return artifact({**res, "persona": persona["id"]}, "sim")
            except asyncio.TimeoutError:
                return unreached(pid, "sim", "timeout")
            finally:
                QUEUE.drop(pid)
                if not caller.done():
                    try:
                        await asyncio.wait_for(caller, timeout=5)
                    except (asyncio.TimeoutError, Exception):  # noqa: BLE001
                        caller.cancel()
        if channel == "web":
            fut = QUEUE.expect(campaign_id, pid)
            await updater.update_status(TaskState.TASK_STATE_WORKING,
                                        message=new_text_message(f"waiting for {pid} on the call screen"))
            try:
                res = await asyncio.wait_for(fut, timeout=float(os.environ.get("VOICE_WEB_WAIT_S", "600")))
                return artifact(res, "web")
            except asyncio.TimeoutError:
                return unreached(pid, "web", "not answered")
            finally:
                QUEUE.drop(pid)
        raise ValueError(f"VOICE_CHANNEL must be auto, sim or web (got {channel!r})")

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task or new_task_from_user_message(context.message)
        if not context.current_task:
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue=event_queue, task_id=task.id, context_id=task.context_id)
        data = next((d for d in get_data_parts(context.message.parts) if isinstance(d, dict)), None)
        if not data or not data.get("policy_ids"):
            await updater.update_status(TaskState.TASK_STATE_REJECTED,
                                        message=new_text_message("expected data part {campaign_id, policy_ids[]}"))
            return
        cid, ids = str(data.get("campaign_id") or "CAMPAIGN"), [str(p) for p in data["policy_ids"]]
        await updater.update_status(TaskState.TASK_STATE_WORKING, message=new_text_message(
            f"calling {len(ids)} customers · backend {campaign_backend()} · channel {os.environ.get('VOICE_CHANNEL', 'auto')}"))
        for pid in ids:  # one call at a time (free-tier friendly; a real dialler would run a pool)
            try:
                res = await self.call_one(cid, pid, updater)
            except Exception as e:  # noqa: BLE001 – one failed call must not end the campaign
                log.exception("call %s failed", pid)
                res = unreached(pid, "error", f"{type(e).__name__}: {e}"[:200])
            await updater.add_artifact(parts=[new_data_part(res, media_type="application/json")], name=f"call:{pid}")
        await updater.update_status(TaskState.TASK_STATE_COMPLETED,
                                    message=new_text_message(f"campaign {cid} done"))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("cancel not supported")


def agent_card(public_url: str) -> AgentCard:
    return AgentCard(
        name="ConsentIQ Callback Voice Agent",
        description="Runs RBI para 85Y post-sale feedback calls (Gemini Live via ADK run_live): AI disclosure, soft "
                    "identity check, 'what were you told?', correction from policy facts, 3-fact teach-back. "
                    "One result artifact per call; no phone numbers or audio.",
        version="1.0.0",
        default_input_modes=["application/json"],
        default_output_modes=["application/json"],
        capabilities=AgentCapabilities(streaming=True, push_notifications=True),
        supported_interfaces=[AgentInterface(protocol_binding="JSONRPC", url=f"{public_url}/a2a",
                                             protocol_version="1.0")],
        skills=[AgentSkill(id="run_callback_campaign", name="Run callback campaign",
                           description="Input {campaign_id, policy_ids[]}; output per-call result artifacts.",
                           tags=["consentiq", "callback", "rbi-85y", "voice"])],
    )


async def api_queue(_: Request) -> JSONResponse:
    return JSONResponse({"queue": QUEUE.view(), "channel": os.environ.get("VOICE_CHANNEL", "auto"),
                         "backend": campaign_backend(), "auth": settings.auth_mode()})


def build_app(host: str = HOST, port: int = PORT) -> Starlette:
    public = os.environ.get("VOICE_PUBLIC_URL", f"http://{host}:{port}").rstrip("/")
    card = agent_card(public)
    push_store = InMemoryPushNotificationConfigStore()
    handler = DefaultRequestHandler(
        agent_executor=VoiceExecutor(f"ws://127.0.0.1:{port}/ws/call"),
        task_store=InMemoryTaskStore(), agent_card=card, push_config_store=push_store,
        push_sender=BasePushNotificationSender(httpx_client=httpx.AsyncClient(timeout=10), config_store=push_store))
    if QUEUE.claim not in ui.CALL_HOOKS:
        ui.CALL_HOOKS.append(QUEUE.claim)
    from app.planner import case_store
    from app.planner.push_receiver import app as push_app

    # One service for Cloud Run: A2A voice agent + call screen + the planner's push receiver (/a2a/push) + the shared
    # case store API (/store/*, only when CONSENTIQ_STORE_TOKEN is set).
    routes = [*create_agent_card_routes(card), *create_jsonrpc_routes(handler, "/a2a"),
              Route("/api/queue", api_queue), *push_app.routes, *case_store.store_routes(), *ui.build_app().routes]
    return Starlette(routes=routes)


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    print(f"ConsentIQ voice agent: http://{HOST}:{PORT}   A2A card /.well-known/agent-card.json · "
          f"auth {settings.auth_mode() or 'none (mock only)'} · campaign backend {campaign_backend()}")
    t0 = time.time()
    uvicorn.run(build_app(), host=HOST, port=PORT, ws_max_size=2 ** 22)
    log.info("stopped after %.0f s", time.time() - t0)


if __name__ == "__main__":
    main()
