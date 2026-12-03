"""MOCK Callback Voice Agent (A2A server) – a stand-in for Mohit's WP1 agent so WP3 can be built and demoed alone.

It speaks the real A2A contract: accepts a campaign task {campaign_id, policy_ids[]} as a data part and
emits one data artifact per "call" {policy_id, outcome, beliefs[], quotes[], rule_ids[], latency_ms[],
tokens_in, tokens_out}, pushing each event to the planner's receiver. No audio, no Gemini, no phone numbers.
Outcomes come from mock_calls.json (others end CONFIRMED). Latency/token numbers are FAKE placeholders.

Run:  python -m app.voice_mock.server        (port 8001; MOCK_CALL_DELAY_S=0.3 between calls)
When WP1 is ready, the real voice agent only has to expose the same agent card + artifact shape.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import pathlib

import httpx
from a2a.helpers import get_data_parts, new_data_part, new_task_from_user_message, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import BasePushNotificationSender, InMemoryPushNotificationConfigStore, InMemoryTaskStore, TaskUpdater
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, TaskState
from starlette.applications import Starlette

SCRIPT = json.loads((pathlib.Path(__file__).with_name("mock_calls.json")).read_text(encoding="utf-8"))["calls"]
HOST = os.environ.get("VOICE_MOCK_HOST", "127.0.0.1")
PORT = int(os.environ.get("VOICE_MOCK_PORT", "8001"))


def fake_call(policy_id: str) -> dict:
    scripted = SCRIPT.get(policy_id, {})
    h = int(hashlib.sha256(policy_id.encode()).hexdigest(), 16)
    result = {
        "policy_id": policy_id,
        "outcome": "CONFIRMED",
        "beliefs": [{"slot": "belief_guaranteed", "value": "false"}, {"slot": "understood_lockin", "value": "true"}],
        "quotes": ["Haan, market-linked hai, guaranteed nahi"],
        "rule_ids": [],
        "post_call_check": {"agrees": True, "model": "mock"},
        # FAKE numbers so the pipeline has a shape to carry – never quote these as measured.
        "latency_ms": [600 + h % 400, 650 + (h >> 8) % 400, 700 + (h >> 16) % 400],
        "tokens_in": 9000 + h % 3000,
        "tokens_out": 2500 + (h >> 4) % 1000,
        "mock": True,
    }
    result.update({k: v for k, v in scripted.items() if k != "_note"})
    if result["outcome"] == "UNREACHED":
        result.update(latency_ms=[], tokens_in=0, tokens_out=0, post_call_check=None)
        result.pop("post_call_check")
    return result


class MockVoiceExecutor(AgentExecutor):
    def __init__(self, delay_s: float) -> None:
        self.delay_s = delay_s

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
        ids = [str(p) for p in data["policy_ids"]]
        await updater.update_status(TaskState.TASK_STATE_WORKING,
                                    message=new_text_message(f"calling {len(ids)} customers (MOCK)"))
        for pid in ids:
            await asyncio.sleep(self.delay_s)
            await updater.add_artifact(parts=[new_data_part(fake_call(pid), media_type="application/json")],
                                       name=f"call:{pid}")
        await updater.update_status(TaskState.TASK_STATE_COMPLETED,
                                    message=new_text_message(f"campaign {data.get('campaign_id')} done"))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("cancel not supported by the mock")


def build_app(delay_s: float | None = None) -> Starlette:
    delay = float(os.environ.get("MOCK_CALL_DELAY_S", "0.3")) if delay_s is None else delay_s
    card = AgentCard(
        name="ConsentIQ Callback Voice Agent (MOCK)",
        description="Runs RBI para 85Y post-sale feedback calls for a campaign; one artifact per call. MOCK build.",
        version="0.1.0",
        default_input_modes=["application/json"],
        default_output_modes=["application/json"],
        capabilities=AgentCapabilities(streaming=True, push_notifications=True),
        supported_interfaces=[AgentInterface(protocol_binding="JSONRPC", url=f"http://{HOST}:{PORT}",
                                             protocol_version="1.0")],
        skills=[AgentSkill(id="run_callback_campaign", name="Run callback campaign",
                           description="Input {campaign_id, policy_ids[]}; output per-call result artifacts.",
                           tags=["consentiq", "callback", "rbi-85y"])],
    )
    push_store = InMemoryPushNotificationConfigStore()
    handler = DefaultRequestHandler(
        agent_executor=MockVoiceExecutor(delay),
        task_store=InMemoryTaskStore(),
        agent_card=card,
        push_config_store=push_store,
        push_sender=BasePushNotificationSender(httpx_client=httpx.AsyncClient(timeout=10), config_store=push_store),
    )
    routes = [*create_agent_card_routes(card), *create_jsonrpc_routes(handler, "/")]
    return Starlette(routes=routes)


def main() -> None:
    import uvicorn
    uvicorn.run(build_app(), host=HOST, port=PORT)


if __name__ == "__main__":
    main()
