"""RabbitMQ EventBus adapter using aio-pika with Topic Exchange, Publisher Confirms, and DLQ."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import structlog

from openinsure.infrastructure.exceptions import ProviderDependencyMissingError
from openinsure.infrastructure.messaging.base import EventBus

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

logger = structlog.get_logger()


class RabbitMQEventBus(EventBus):
    """AMQP 0-9-1 event bus backed by RabbitMQ (aio-pika)."""

    def __init__(
        self,
        amqp_url: str,
        *,
        exchange_name: str = "openinsure.events",
        default_queue_name: str = "openinsure.events.queue",
    ) -> None:
        self._url = amqp_url
        self._exchange_name = exchange_name
        self._dlx_name = f"{exchange_name}.dlx"
        self._dlq_name = f"{default_queue_name}.dlq"
        self._default_queue_name = default_queue_name
        self._connection: Any = None
        self._channel: Any = None
        self._exchange: Any = None

    async def _ensure_connected(self) -> None:
        if self._exchange is not None:
            return
        try:
            import aio_pika
        except ImportError as exc:
            raise ProviderDependencyMissingError(
                "aio-pika is required for RabbitMQ messaging. Install with: pip install -e '.[selfhosted]'"
            ) from exc

        self._connection = await aio_pika.connect_robust(self._url)
        self._channel = await self._connection.channel(publisher_confirms=True)
        await self._channel.set_qos(prefetch_count=20)

        # Declare Dead Letter Exchange + Dead Letter Queue
        dlx = await self._channel.declare_exchange(self._dlx_name, aio_pika.ExchangeType.TOPIC, durable=True)
        dlq = await self._channel.declare_queue(self._dlq_name, durable=True)
        await dlq.bind(dlx, routing_key="#")

        # Declare primary Topic Exchange
        self._exchange = await self._channel.declare_exchange(
            self._exchange_name,
            aio_pika.ExchangeType.TOPIC,
            durable=True,
        )

    async def publish(
        self,
        event_type: str,
        subject: str,
        data: dict[str, Any],
        *,
        event_id: str | None = None,
        correlation_id: str | None = None,
    ) -> None:
        await self._ensure_connected()
        import aio_pika

        eid = event_id or str(uuid4())
        body = json.dumps(
            {
                "id": eid,
                "event_type": event_type,
                "subject": subject,
                "correlation_id": correlation_id,
                "data": data,
            },
            default=str,
        ).encode("utf-8")

        message = aio_pika.Message(
            body=body,
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=eid,
            correlation_id=correlation_id,
            type=event_type,
        )
        await self._exchange.publish(message, routing_key=event_type)

    async def subscribe(
        self,
        routing_pattern: str,
        handler: Callable[[dict[str, Any]], Awaitable[None]],
        *,
        queue_name: str | None = None,
    ) -> None:
        await self._ensure_connected()
        qname = queue_name or self._default_queue_name
        queue = await self._channel.declare_queue(
            qname,
            durable=True,
            arguments={"x-dead-letter-exchange": self._dlx_name},
        )
        await queue.bind(self._exchange, routing_key=routing_pattern)

        async def _on_message(msg: Any) -> None:
            async with msg.process(requeue=False):
                payload = json.loads(msg.body.decode("utf-8"))
                await handler(payload)

        await queue.consume(_on_message)

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = None
            self._channel = None
            self._exchange = None
