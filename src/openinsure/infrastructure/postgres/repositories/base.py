"""Generic SQLAlchemy 2.x Async repository base for OpenInsure PostgreSQL."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import func, select

from openinsure.infrastructure.exceptions import DatabaseConcurrencyError
from openinsure.infrastructure.repository import BaseRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, UUID):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    return str(obj)


def normalize_json_dict(payload: dict[str, Any]) -> dict[str, Any]:
    """Ensure a dictionary is cleanly JSON-serializable for JSONB storage."""
    return json.loads(json.dumps(payload, default=_json_default))  # type: ignore[no-any-return]


def parse_dt(value: Any) -> datetime | None:
    """Parse an ISO-8601 string or datetime into a timezone-aware UTC datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


def parse_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


class PostgresEntityRepository(BaseRepository):
    """Base repository for ORM models inheriting ``EntityMixin``.

    Supports:
    - Indexed projection columns + full JSONB payload round-tripping
    - Optimistic locking via ``version``
    - Soft delete (``deleted_at``) and ``restore()``
    - Optional external ``AsyncSession`` for multi-repository Unit-of-Work transactions
    """

    model_cls: type[Any]
    indexed_columns: tuple[str, ...] = ()

    def __init__(self, db: PostgresDatabaseAdapter) -> None:
        self._db = db

    def _extract_columns(self, _entity: dict[str, Any]) -> dict[str, Any]:
        """Extract indexed SQL column values from the entity dict."""
        return {}

    def _hydrate(self, row: Any) -> dict[str, Any]:
        payload = dict(row.data or {})
        payload["id"] = str(row.id)
        payload["version"] = row.version
        if "created_at" not in payload and row.created_at is not None:
            payload["created_at"] = row.created_at.isoformat()
        if row.updated_at is not None:
            payload["updated_at"] = row.updated_at.isoformat()
        if row.deleted_at is not None:
            payload["deleted_at"] = row.deleted_at.isoformat()
        return payload

    def _matches_filters(self, entity: dict[str, Any], filters: dict[str, Any]) -> bool:
        for key, expected in filters.items():
            if expected is None:
                continue
            val = entity.get(key)
            if isinstance(expected, str) and isinstance(val, str):
                if val.lower() != expected.lower():
                    return False
            elif val != expected:
                return False
        return True

    async def _after_write(self, session: AsyncSession, row: Any, *, is_create: bool) -> None:
        """Hook for subclasses (e.g. writing temporal history snapshots)."""

    async def create(
        self,
        entity: dict[str, Any],
        *,
        session: AsyncSession | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        entity_copy = dict(entity)
        entity_id = str(entity_copy.get("id") or uuid4())
        entity_copy["id"] = entity_id
        entity_copy.setdefault("created_at", now.isoformat())
        entity_copy["updated_at"] = now.isoformat()
        entity_copy["version"] = 1

        normalized = normalize_json_dict(entity_copy)
        cols = self._extract_columns(normalized)

        async def _op(sess: AsyncSession) -> dict[str, Any]:
            row = self.model_cls(
                id=entity_id,
                version=1,
                data=normalized,
                created_at=parse_dt(normalized.get("created_at")) or now,
                updated_at=now,
                **cols,
            )
            sess.add(row)
            await sess.flush()
            await self._after_write(sess, row, is_create=True)
            return self._hydrate(row)

        if session is not None:
            return await _op(session)
        async with self._db.session() as sess:
            return await _op(sess)

    async def get_by_id(
        self,
        entity_id: UUID | str,
        *,
        include_deleted: bool = False,
        session: AsyncSession | None = None,
    ) -> dict[str, Any] | None:
        eid = str(entity_id)

        async def _op(sess: AsyncSession) -> dict[str, Any] | None:
            stmt = select(self.model_cls).where(self.model_cls.id == eid)
            if not include_deleted:
                stmt = stmt.where(self.model_cls.deleted_at.is_(None))
            result = await sess.execute(stmt)
            row = result.scalar_one_or_none()
            return self._hydrate(row) if row is not None else None

        if session is not None:
            return await _op(session)
        async with self._db.session() as sess:
            return await _op(sess)

    async def list_all(
        self,
        filters: dict[str, Any] | None = None,
        skip: int = 0,
        limit: int = 50,
        *,
        include_deleted: bool = False,
        session: AsyncSession | None = None,
    ) -> list[dict[str, Any]]:
        skip = max(0, int(skip))
        limit = max(1, min(int(limit), 10000))
        filters = filters or {}

        async def _op(sess: AsyncSession) -> list[dict[str, Any]]:
            stmt = select(self.model_cls)
            if not include_deleted:
                stmt = stmt.where(self.model_cls.deleted_at.is_(None))

            remaining_filters: dict[str, Any] = {}
            for key, val in filters.items():
                if val is None:
                    continue
                if key in self.indexed_columns and hasattr(self.model_cls, key):
                    stmt = stmt.where(getattr(self.model_cls, key) == val)
                else:
                    remaining_filters[key] = val

            stmt = stmt.order_by(self.model_cls.created_at.desc())
            if not remaining_filters:
                stmt = stmt.offset(skip).limit(limit)
                rows = (await sess.execute(stmt)).scalars().all()
                return [self._hydrate(r) for r in rows]

            rows = (await sess.execute(stmt)).scalars().all()
            matched = [h for r in rows if self._matches_filters(h := self._hydrate(r), remaining_filters)]
            return matched[skip : skip + limit]

        if session is not None:
            return await _op(session)
        async with self._db.session() as sess:
            return await _op(sess)

    async def update(
        self,
        entity_id: UUID | str,
        updates: dict[str, Any],
        *,
        expected_version: int | None = None,
        session: AsyncSession | None = None,
    ) -> dict[str, Any] | None:
        eid = str(entity_id)
        now = datetime.now(UTC)

        async def _op(sess: AsyncSession) -> dict[str, Any] | None:
            stmt = select(self.model_cls).where(self.model_cls.id == eid, self.model_cls.deleted_at.is_(None))
            row = (await sess.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None

            check_ver = expected_version if expected_version is not None else updates.get("expected_version")
            if check_ver is not None and row.version != int(check_ver):
                table = self.model_cls.__tablename__
                msg = f"Optimistic lock conflict on {table}:{eid} (expected v{check_ver}, actual v{row.version})"
                raise DatabaseConcurrencyError(msg)

            merged = dict(row.data or {})
            clean_updates = {k: v for k, v in updates.items() if k not in {"id", "expected_version", "version"}}
            merged.update(clean_updates)
            merged["id"] = eid
            merged["updated_at"] = now.isoformat()
            merged["version"] = row.version + 1

            normalized = normalize_json_dict(merged)
            row.data = normalized
            row.version = row.version + 1
            row.updated_at = now
            for col_name, col_val in self._extract_columns(normalized).items():
                setattr(row, col_name, col_val)

            await sess.flush()
            await self._after_write(sess, row, is_create=False)
            return self._hydrate(row)

        if session is not None:
            return await _op(session)
        async with self._db.session() as sess:
            return await _op(sess)

    async def delete(
        self,
        entity_id: UUID | str,
        *,
        hard: bool = False,
        session: AsyncSession | None = None,
    ) -> bool:
        eid = str(entity_id)

        async def _op(sess: AsyncSession) -> bool:
            stmt = select(self.model_cls).where(self.model_cls.id == eid)
            if not hard:
                stmt = stmt.where(self.model_cls.deleted_at.is_(None))
            row = (await sess.execute(stmt)).scalar_one_or_none()
            if row is None:
                return False
            if hard:
                await sess.delete(row)
            else:
                row.deleted_at = datetime.now(UTC)
            await sess.flush()
            return True

        if session is not None:
            return await _op(session)
        async with self._db.session() as sess:
            return await _op(sess)

    async def restore(
        self,
        entity_id: UUID | str,
        *,
        session: AsyncSession | None = None,
    ) -> bool:
        eid = str(entity_id)

        async def _op(sess: AsyncSession) -> bool:
            stmt = select(self.model_cls).where(self.model_cls.id == eid, self.model_cls.deleted_at.is_not(None))
            row = (await sess.execute(stmt)).scalar_one_or_none()
            if row is None:
                return False
            row.deleted_at = None
            row.updated_at = datetime.now(UTC)
            await sess.flush()
            return True

        if session is not None:
            return await _op(session)
        async with self._db.session() as sess:
            return await _op(sess)

    async def count(
        self,
        filters: dict[str, Any] | None = None,
        *,
        include_deleted: bool = False,
        session: AsyncSession | None = None,
    ) -> int:
        filters = filters or {}

        async def _op(sess: AsyncSession) -> int:
            remaining = {k: v for k, v in filters.items() if v is not None and k not in self.indexed_columns}
            if remaining:
                items = await self.list_all(
                    filters=filters, skip=0, limit=10000, include_deleted=include_deleted, session=sess
                )
                return len(items)

            stmt = select(func.count()).select_from(self.model_cls)
            if not include_deleted:
                stmt = stmt.where(self.model_cls.deleted_at.is_(None))
            for key, val in filters.items():
                if val is not None and hasattr(self.model_cls, key):
                    stmt = stmt.where(getattr(self.model_cls, key) == val)
            result = await sess.execute(stmt)
            return int(result.scalar_one())

        if session is not None:
            return await _op(session)
        async with self._db.session() as sess:
            return await _op(sess)
