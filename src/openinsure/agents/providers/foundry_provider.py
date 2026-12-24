"""Async-safe wrapper around the existing Microsoft Foundry Agent Client.

Runs synchronous ``responses.create`` calls inside ``asyncio.to_thread`` so
Foundry invocations never block the FastAPI asyncio event loop.
"""

from __future__ import annotations

import asyncio
from typing import Any


class FoundryRuntimeProvider:
    """Adapter exposing FoundryAgentClient under the unified AgentRuntime contract."""

    def __init__(self, foundry_client: Any | None = None) -> None:
        self._client = foundry_client

    def _get_client(self) -> Any:
        if self._client is None:
            from openinsure.agents.foundry_client import get_foundry_client

            self._client = get_foundry_client()
        return self._client

    @property
    def is_available(self) -> bool:
        return bool(self._get_client().is_available)

    async def invoke(
        self,
        agent_name: str,
        message: str,
        *,
        conversation_id: str | None = None,
        timeout: float | None = None,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        client = self._get_client()
        if not asyncio.iscoroutinefunction(client.invoke):
            return await asyncio.to_thread(client.invoke, agent_name, message)  # type: ignore[no-any-return]
        return await client.invoke(  # type: ignore[no-any-return]
            agent_name,
            message,
            conversation_id=conversation_id,
            timeout=timeout,
        )
