"""PostgreSQL async database adapter built on SQLAlchemy 2.x Async.

Provides:
- Connection pooling (for PostgreSQL via ``asyncpg``) and SQLite-async support
  for hermetic unit/integration testing.
- Explicit ``UnitOfWork`` / ``transaction()`` context manager with automatic
  commit on success and rollback on failure.
- Translation of driver integrity/operational exceptions into backend-agnostic
  ``DatabaseIntegrityError`` and ``DatabaseConnectionError``.
- Retry with exponential backoff for transient PostgreSQL errors (deadlock,
  serialization failure, connection reset).
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

import structlog
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from openinsure.infrastructure.exceptions import (
    DatabaseConnectionError,
    DatabaseError,
    DatabaseIntegrityError,
    parse_constraint_name,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

logger = structlog.get_logger()

_PG_TRANSIENT_SQLSTATES = {"40001", "40P01", "08001", "08006", "57P01"}


def _extract_pg_sqlstate(exc: BaseException) -> str | None:
    orig = getattr(exc, "orig", None)
    if orig is None:
        return None
    for attr in ("sqlstate", "pgcode"):
        val = getattr(orig, attr, None)
        if val:
            return str(val)
    return None


def _is_transient_pg_error(exc: BaseException) -> bool:
    if isinstance(exc, OperationalError):
        state = _extract_pg_sqlstate(exc)
        if state in _PG_TRANSIENT_SQLSTATES:
            return True
        msg = str(exc).lower()
        return any(kw in msg for kw in ("deadlock", "connection", "timeout", "serialization"))
    return False


def translate_sqlalchemy_error(exc: SQLAlchemyError) -> DatabaseError:
    """Translate a SQLAlchemy exception into a backend-agnostic DatabaseError."""
    if isinstance(exc, IntegrityError):
        raw_msg = str(getattr(exc, "orig", exc))
        sqlstate = _extract_pg_sqlstate(exc)
        constraint = parse_constraint_name(raw_msg)
        lower_msg = raw_msg.lower()
        is_unique = sqlstate == "23505" or "unique" in lower_msg or "duplicate" in lower_msg
        is_check = sqlstate == "23514" or "check constraint" in lower_msg
        is_fk = sqlstate == "23503" or "foreign key" in lower_msg
        return DatabaseIntegrityError(
            raw_msg,
            constraint=constraint,
            is_unique=is_unique,
            is_check=is_check,
            is_foreign_key=is_fk,
        )
    if isinstance(exc, OperationalError):
        return DatabaseConnectionError(str(exc))
    return DatabaseError(str(exc))


class PostgresDatabaseAdapter:
    """Async SQLAlchemy 2.x database adapter for PostgreSQL (and async SQLite in tests)."""

    def __init__(
        self,
        database_url: str,
        *,
        pool_size: int = 10,
        max_overflow: int = 20,
        echo: bool = False,
    ) -> None:
        self._url = database_url
        engine_kwargs: dict[str, Any] = {"echo": echo, "pool_pre_ping": True}
        if not database_url.startswith("sqlite"):
            engine_kwargs["pool_size"] = pool_size
            engine_kwargs["max_overflow"] = max_overflow

        self._engine: AsyncEngine = create_async_engine(database_url, **engine_kwargs)
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    @property
    def engine(self) -> AsyncEngine:
        return self._engine

    @property
    def is_postgres(self) -> bool:
        return self._url.startswith("postgresql")

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield an AsyncSession that commits on success and rolls back on error."""
        async with self._session_factory() as sess:
            try:
                yield sess
                await sess.commit()
            except SQLAlchemyError as exc:
                await sess.rollback()
                raise translate_sqlalchemy_error(exc) from exc
            except Exception:
                await sess.rollback()
                raise

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """Explicit Unit-of-Work transaction context (commits all writes atomically)."""
        async with self._session_factory() as sess, sess.begin():
            try:
                yield sess
            except SQLAlchemyError as exc:
                raise translate_sqlalchemy_error(exc) from exc

    @retry(
        retry=retry_if_exception(_is_transient_pg_error),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.2, min=0.2, max=2.0),
        reraise=True,
    )
    async def health_check(self) -> bool:
        """Verify database connectivity with ``SELECT 1``."""
        try:
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError as exc:
            logger.warning("postgres.health_check_failed", error=str(exc))
            return False

    async def create_all_tables(self) -> None:
        """Create all ORM tables (used in test setup and fresh dev databases)."""
        from openinsure.infrastructure.postgres.models import Base

        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def drop_all_tables(self) -> None:
        """Drop all ORM tables (test teardown only)."""
        from openinsure.infrastructure.postgres.models import Base

        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    async def dispose(self) -> None:
        """Close all pooled connections cleanly."""
        await self._engine.dispose()
