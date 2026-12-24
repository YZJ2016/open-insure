"""Backend-agnostic EventBus interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable


class EventBus(ABC):
    """Abstract event bus implemented by RabbitMQEventBus and Azure EventBusAdapter."""

    @abstractmethod
    async def publish(
        self,
        event_type: str,
        subject: str,
        data: dict[str, Any],
        *,
        event_id: str | None = None,
        correlation_id: str | None = None,
    ) -> None: ...

    @abstractmethod
    async def subscribe(
        self,
        routing_pattern: str,
        handler: Callable[[dict[str, Any]], Awaitable[None]],
        *,
        queue_name: str | None = None,
    ) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...
