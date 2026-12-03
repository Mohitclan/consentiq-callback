"""Campaign call queue: the A2A executor puts each policy on the line; whoever places the call (the browser call
screen, or the simulated customer) finishes it through the /ws/call bridge, and the bridge's CALL_HOOKS hand the
result back here instead of filing it under WEB-CALLS. One process, one event loop."""
from __future__ import annotations

import asyncio
from typing import Any


class CampaignQueue:
    def __init__(self) -> None:
        self.pending: dict[str, tuple[str, asyncio.Future]] = {}  # policy_id -> (campaign_id, future)

    def expect(self, campaign_id: str, policy_id: str) -> asyncio.Future:
        fut = asyncio.get_running_loop().create_future()
        self.pending[policy_id] = (campaign_id, fut)
        return fut

    def drop(self, policy_id: str) -> None:
        self.pending.pop(policy_id, None)

    def claim(self, result: dict[str, Any]) -> dict[str, Any] | None:
        """CALL_HOOKS entry: take a finished bridge call if a campaign is waiting for this policy."""
        item = self.pending.pop(str(result.get("policy_id")), None)
        if not item or item[1].done():
            return None
        campaign_id, fut = item
        fut.set_result(result)
        return {"stored": 0, "cases": [], "campaign_id": campaign_id, "via": "a2a"}

    def view(self) -> list[dict[str, str]]:
        return [{"policy_id": p, "campaign_id": c} for p, (c, f) in self.pending.items() if not f.done()]


QUEUE = CampaignQueue()
