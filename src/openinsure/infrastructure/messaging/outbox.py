"""Transactional Outbox & Consumer Inbox manager backed by PostgreSQL (SQLAlchemy 2.x Async)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import structlog
from sqlalchemy import select

from openinsure.infrastructure.postgres.models import DomainEventRow, InboxEventRow, OutboxEventRow
from openinsure.infrastructure.postgres.repositories.base import normalize_json_dict

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from openinsure.infrastructure.messaging.base import EventBus
    from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter

logger = structlog.get_logger()


class OutboxManager:
    """Guarantees at-least-once event publishing via Transactional Outbox + Inbox deduplication."""

    def __init__(self, db: PostgresDatabaseAdapter) -> None:
        self._db = db

    async def enqueue(
        self,
        event_type: str,
        subject: str,
        payload: dict[str, Any],
        *,
        correlation_id: str | None = None,
        session: AsyncSession | None = None,
    ) -> str:
        """Write to ``domain_events`` and ``outbox_events`` atomically (joins caller's transaction if given)."""
        event_id = str(uuid4())
        now = datetime.now(UTC)
        clean_payload = normalize_json_dict(payload)

        async def _write(sess: AsyncSession) -> str:
            sess.add(
                DomainEventRow(
                    event_id=event_id,
                    event_type=event_type,
                    subject=subject,
                    correlation_id=correlation_id,
                    payload=clean_payload,
                    occurred_at=now,
                )
            )
            sess.add(
                OutboxEventRow(
                    id=event_id,
                    event_type=event_type,
                    routing_key=event_type,
                    subject=subject,
                    correlation_id=correlation_id,
                    payload=clean_payload,
                    status="pending",
                    attempts=0,
                    next_attempt_at=now,
                    created_at=now,
                )
            )
            await sess.flush()
            return event_id

        if session is not None:
            return await _write(session)
        async with self._db.session() as sess:
            return await _write(sess)

    async def publish_pending(
        self,
        event_bus: EventBus,
        *,
        batch_size: int = 50,
        max_attempts: int = 5,
    ) -> dict[str, int]:
        """Publish due outbox events to *event_bus* with exponential retry and dead-lettering."""
        now = datetime.now(UTC)
        stats = {"published": 0, "retried": 0, "dead_lettered": 0}

        async with self._db.session() as sess:
            stmt = (
                select(OutboxEventRow)
                .where(
                    OutboxEventRow.status.in_(["pending", "retry"]),
                    OutboxEventRow.next_attempt_at <= now,
                )
                .order_by(OutboxEventRow.created_at.asc())
                .limit(batch_size)
            )
            rows = (await sess.execute(stmt)).scalars().all()

            for row in rows:
                try:
                    await event_bus.publish(
                        row.event_type,
                        row.subject,
                        dict(row.payload or {}),
                        event_id=row.id,
                        correlation_id=row.correlation_id,
                    )
                    row.status = "published"
                    row.published_at = datetime.now(UTC)
                    row.last_error = None
                    stats["published"] += 1
                except Exception as exc:
                    row.attempts += 1
                    row.last_error = str(exc)[:500]
                    if row.attempts >= max_attempts:
                        row.status = "dead_letter"
                        stats["dead_lettered"] += 1
                        logger.exception(
                            "outbox.dead_lettered", event_id=row.id, event_type=row.event_type, error=row.last_error
                        )
                    else:
                        backoff_s = min(300, 2**row.attempts)
                        row.status = "retry"
                        row.next_attempt_at = datetime.now(UTC) + timedelta(seconds=backoff_s)
                        stats["retried"] += 1
            await sess.flush()

        return stats

    async def mark_inbox_processed(self, event_id: str, consumer_name: str) -> bool:
        """Record an event as processed by *consumer_name*.

        Returns ``True`` if newly recorded, or ``False`` if already processed (idempotent skip).
        """
        async with self._db.session() as sess:
            existing = (
                await sess.execute(
                    select(InboxEventRow).where(
                        InboxEventRow.event_id == event_id,
                        InboxEventRow.consumer_name == consumer_name,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return False
            sess.add(InboxEventRow(event_id=event_id, consumer_name=consumer_name, processed_at=datetime.now(UTC)))
            await sess.flush()
            return True
