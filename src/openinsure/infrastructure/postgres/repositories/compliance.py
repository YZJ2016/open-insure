"""PostgreSQL compliance repository (EU AI Act decision records & audit events)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select

from openinsure.infrastructure.postgres.models import AuditEventRow, DecisionRecordRow
from openinsure.infrastructure.postgres.repositories.base import normalize_json_dict, parse_dt
from openinsure.infrastructure.repository import BaseRepository

if TYPE_CHECKING:
    from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter


class PostgresComplianceRepository(BaseRepository):
    """Implements the full ComplianceRepository contract on PostgreSQL."""

    def __init__(self, db: PostgresDatabaseAdapter) -> None:
        self._db = db

    # -- BaseRepository interface (delegates to decision records) ------------

    async def create(self, entity: dict[str, Any]) -> dict[str, Any]:
        return await self.add_decision(entity)

    async def get_by_id(self, entity_id: UUID | str) -> dict[str, Any] | None:
        return await self.get_decision(str(entity_id))

    async def list_all(
        self,
        filters: dict[str, Any] | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        filters = filters or {}
        return await self.list_decisions(
            agent_id=filters.get("agent_id"),
            decision_type=filters.get("decision_type"),
            entity_id=filters.get("entity_id"),
            entity_type=filters.get("entity_type"),
            skip=skip,
            limit=limit,
        )

    async def update(self, entity_id: UUID | str, updates: dict[str, Any]) -> dict[str, Any] | None:
        did = str(entity_id)
        async with self._db.session() as sess:
            row = (
                await sess.execute(select(DecisionRecordRow).where(DecisionRecordRow.decision_id == did))
            ).scalar_one_or_none()
            if row is None:
                return None
            merged = dict(row.data or {})
            merged.update(updates)
            row.data = normalize_json_dict(merged)
            await sess.flush()
            return dict(row.data)

    async def delete(self, entity_id: UUID | str) -> bool:
        did = str(entity_id)
        async with self._db.session() as sess:
            res = await sess.execute(delete(DecisionRecordRow).where(DecisionRecordRow.decision_id == did))
            return bool(res.rowcount)

    async def count(self, filters: dict[str, Any] | None = None) -> int:
        filters = filters or {}
        return await self.count_decisions(
            agent_id=filters.get("agent_id"),
            decision_type=filters.get("decision_type"),
            entity_id=filters.get("entity_id"),
        )

    # -- Decision records ----------------------------------------------------

    async def add_decision(self, record: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(UTC)
        payload = dict(record)
        decision_id = str(payload.get("decision_id") or payload.get("id") or uuid4())
        payload["decision_id"] = decision_id
        payload.setdefault("id", decision_id)
        payload.setdefault("created_at", now.isoformat())
        normalized = normalize_json_dict(payload)

        conf = normalized.get("confidence")
        conf_float = float(conf) if conf is not None else None

        async with self._db.session() as sess:
            row = DecisionRecordRow(
                decision_id=decision_id,
                agent_id=str(normalized.get("agent_id") or "unknown"),
                decision_type=str(normalized.get("decision_type") or "general"),
                entity_id=str(normalized["entity_id"]) if normalized.get("entity_id") is not None else None,
                entity_type=str(normalized["entity_type"]) if normalized.get("entity_type") is not None else None,
                confidence=conf_float,
                model_used=normalized.get("model_used"),
                human_oversight=normalized.get("human_oversight"),
                data=normalized,
                created_at=parse_dt(normalized.get("created_at")) or now,
            )
            sess.add(row)
            await sess.flush()
            return dict(row.data)

    async def store_decision(self, record: dict[str, Any]) -> dict[str, Any]:
        return await self.add_decision(record)

    async def get_decision(self, decision_id: str) -> dict[str, Any] | None:
        async with self._db.session() as sess:
            row = (
                await sess.execute(select(DecisionRecordRow).where(DecisionRecordRow.decision_id == str(decision_id)))
            ).scalar_one_or_none()
            return dict(row.data) if row is not None else None

    async def list_decisions(
        self,
        *,
        agent_id: str | None = None,
        decision_type: str | None = None,
        entity_id: str | None = None,
        entity_type: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        async with self._db.session() as sess:
            stmt = select(DecisionRecordRow)
            if agent_id:
                stmt = stmt.where(DecisionRecordRow.agent_id == agent_id)
            if decision_type:
                stmt = stmt.where(DecisionRecordRow.decision_type == decision_type)
            if entity_id:
                stmt = stmt.where(DecisionRecordRow.entity_id == str(entity_id))
            if entity_type:
                stmt = stmt.where(DecisionRecordRow.entity_type == entity_type)
            stmt = (
                stmt.order_by(DecisionRecordRow.created_at.desc()).offset(max(0, skip)).limit(max(1, min(limit, 10000)))
            )
            rows = (await sess.execute(stmt)).scalars().all()
            return [dict(r.data) for r in rows]

    async def count_decisions(
        self,
        *,
        agent_id: str | None = None,
        decision_type: str | None = None,
        entity_id: str | None = None,
    ) -> int:
        async with self._db.session() as sess:
            stmt = select(func.count()).select_from(DecisionRecordRow)
            if agent_id:
                stmt = stmt.where(DecisionRecordRow.agent_id == agent_id)
            if decision_type:
                stmt = stmt.where(DecisionRecordRow.decision_type == decision_type)
            if entity_id:
                stmt = stmt.where(DecisionRecordRow.entity_id == str(entity_id))
            return int((await sess.execute(stmt)).scalar_one())

    # -- Audit events --------------------------------------------------------

    async def add_audit_event(self, event: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(UTC)
        payload = dict(event)
        eid = str(payload.get("id") or uuid4())
        payload["id"] = eid
        payload.setdefault("created_at", now.isoformat())
        normalized = normalize_json_dict(payload)

        async with self._db.session() as sess:
            row = AuditEventRow(
                id=eid,
                entity_type=normalized.get("entity_type"),
                entity_id=str(normalized["entity_id"]) if normalized.get("entity_id") is not None else None,
                action=normalized.get("action"),
                actor=normalized.get("actor"),
                data=normalized,
                created_at=parse_dt(normalized.get("created_at")) or now,
            )
            sess.add(row)
            await sess.flush()
            return dict(row.data)

    async def store_audit_event(self, event: dict[str, Any]) -> dict[str, Any]:
        return await self.add_audit_event(event)

    async def list_audit_events(
        self,
        *,
        entity_type: str | None = None,
        entity_id: str | None = None,
        action: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        async with self._db.session() as sess:
            stmt = select(AuditEventRow)
            if entity_type:
                stmt = stmt.where(AuditEventRow.entity_type == entity_type)
            if entity_id:
                stmt = stmt.where(AuditEventRow.entity_id == str(entity_id))
            if action:
                stmt = stmt.where(AuditEventRow.action == action)
            stmt = stmt.order_by(AuditEventRow.created_at.desc()).offset(max(0, skip)).limit(max(1, min(limit, 10000)))
            rows = (await sess.execute(stmt)).scalars().all()
            return [dict(r.data) for r in rows]

    async def count_audit_events(
        self,
        *,
        entity_type: str | None = None,
        entity_id: str | None = None,
        action: str | None = None,
    ) -> int:
        async with self._db.session() as sess:
            stmt = select(func.count()).select_from(AuditEventRow)
            if entity_type:
                stmt = stmt.where(AuditEventRow.entity_type == entity_type)
            if entity_id:
                stmt = stmt.where(AuditEventRow.entity_id == str(entity_id))
            if action:
                stmt = stmt.where(AuditEventRow.action == action)
            return int((await sess.execute(stmt)).scalar_one())

    async def clear_audit_events(self) -> int:
        async with self._db.session() as sess:
            res = await sess.execute(delete(AuditEventRow))
            return int(res.rowcount or 0)

    async def get_stats(self) -> dict[str, Any]:
        total_decisions = await self.count_decisions()
        total_audit = await self.count_audit_events()
        async with self._db.session() as sess:
            avg_conf = (await sess.execute(select(func.avg(DecisionRecordRow.confidence)))).scalar_one_or_none()
            oversight_count = (
                await sess.execute(
                    select(func.count())
                    .select_from(DecisionRecordRow)
                    .where(DecisionRecordRow.human_oversight.in_(["required", "recommended"]))
                )
            ).scalar_one()
        return {
            "total_decisions": total_decisions,
            "total_audit_events": total_audit,
            "average_confidence": round(float(avg_conf), 4) if avg_conf is not None else None,
            "human_oversight_flagged": int(oversight_count),
        }
