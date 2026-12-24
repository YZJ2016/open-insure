"""Standalone Outbox Publisher Worker.

Run via: ``python -m openinsure.workers.outbox_publisher``
"""

from __future__ import annotations

import asyncio
import contextlib
import signal

import structlog

from openinsure.config import get_settings
from openinsure.infrastructure.factory import get_event_bus, get_postgres_database_adapter
from openinsure.infrastructure.messaging.outbox import OutboxManager

logger = structlog.get_logger()


async def run_outbox_worker(*, poll_interval_seconds: float = 2.0) -> None:
    """Continuously drain PostgreSQL ``outbox_events`` into the configured EventBus."""
    settings = get_settings()
    db = get_postgres_database_adapter()
    bus = get_event_bus()
    if db is None or bus is None:
        logger.error(
            "outbox_worker.not_configured",
            database=settings.resolved_database_provider,
            event_bus=settings.resolved_event_bus_provider,
        )
        return

    outbox = OutboxManager(db)
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop_event.set)

    logger.info("outbox_worker.started", poll_interval=poll_interval_seconds)
    try:
        while not stop_event.is_set():
            stats = await outbox.publish_pending(bus)
            if any(stats.values()):
                logger.info("outbox_worker.batch", **stats)
            await asyncio.sleep(poll_interval_seconds)
    finally:
        await bus.close()
        await db.dispose()
        logger.info("outbox_worker.stopped")


if __name__ == "__main__":
    asyncio.run(run_outbox_worker())
