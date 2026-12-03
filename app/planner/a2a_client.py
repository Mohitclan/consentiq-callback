"""A2A client: Planner -> Callback Voice Agent.

Sends one campaign task {campaign_id, policy_ids[]} as a data part, asks the voice agent to push every
task event (one artifact per finished call) to our push receiver, and returns immediately.
`fetch_task` is the pull fallback when a push was missed.
"""
from __future__ import annotations

from typing import Any

import httpx
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.helpers import get_data_parts, new_data_message
from a2a.types import (
    GetTaskRequest,
    Role,
    SendMessageConfiguration,
    SendMessageRequest,
    TaskPushNotificationConfig,
)

TIMEOUT = httpx.Timeout(30.0)


async def _client(base_url: str, http: httpx.AsyncClient):
    card = await A2ACardResolver(httpx_client=http, base_url=base_url).get_agent_card()
    return card, await create_client(agent=card, client_config=ClientConfig(streaming=False, httpx_client=http))


async def send_campaign(voice_agent_url: str, campaign_id: str, policy_ids: list[str],
                        push_url: str, push_token: str) -> dict[str, Any]:
    """Start the campaign on the voice agent. Returns {task_id, state, agent_name}."""
    payload = {"campaign_id": campaign_id, "policy_ids": list(policy_ids)}
    message = new_data_message(payload, media_type="application/json", role=Role.ROLE_USER)
    request = SendMessageRequest(
        message=message,
        configuration=SendMessageConfiguration(
            task_push_notification_config=TaskPushNotificationConfig(url=push_url, token=push_token),
            return_immediately=True,
        ),
    )
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        card, client = await _client(voice_agent_url, http)
        if not card.capabilities.push_notifications:
            raise RuntimeError(f"voice agent '{card.name}' does not advertise push notifications")
        task_id, state = None, None
        try:
            async for event in client.send_message(request):
                if event.HasField("task"):
                    task_id, state = event.task.id, event.task.status.state
                elif event.HasField("status_update"):
                    task_id, state = event.status_update.task_id, event.status_update.status.state
                if task_id:
                    break
        finally:
            await client.close()
    if not task_id:
        raise RuntimeError("voice agent did not return a task")
    from a2a.types import TaskState
    return {"task_id": task_id, "state": TaskState.Name(state) if state is not None else None, "agent_name": card.name}


async def fetch_task(voice_agent_url: str, task_id: str) -> dict[str, Any]:
    """Pull the task (state + every call artifact) – used by campaign_status to repair missed pushes."""
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        _, client = await _client(voice_agent_url, http)
        try:
            task = await client.get_task(GetTaskRequest(id=task_id))
        finally:
            await client.close()
    from a2a.types import TaskState
    results = []
    for art in task.artifacts:
        results.extend(d for d in get_data_parts(art.parts) if isinstance(d, dict))
    return {"state": TaskState.Name(task.status.state), "results": results}
