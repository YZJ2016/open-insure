"""PostgreSQL repositories for the 11 previously in-memory services."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, select

from openinsure.infrastructure.postgres.models import (
    DocumentRow,
    EscalationRow,
    GdprConsentRow,
    GdprErasureLogRow,
    LearningSignalRow,
    PartyRow,
    PolicyTransactionRow,
    RenewalQueueRow,
    SubrogationRow,
    WorkflowExecutionRow,
    WorkflowStepExecutionRow,
    WorkItemRow,
)
from openinsure.infrastructure.postgres.repositories.base import (
    PostgresEntityRepository,
    normalize_json_dict,
    parse_decimal,
    parse_dt,
)


class PostgresPartyRepository(PostgresEntityRepository):
    model_cls = PartyRow
    indexed_columns = ("normalized_name", "party_type", "tax_id", "email", "domain")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        name = str(entity.get("name") or entity.get("legal_name") or "")
        return {
            "name": name,
            "normalized_name": str(entity.get("normalized_name") or name.strip().lower()),
            "party_type": str(entity.get("party_type") or "organization"),
            "tax_id": entity.get("tax_id"),
            "email": entity.get("email"),
            "domain": entity.get("domain"),
        }

    async def find_by_tax_id(self, tax_id: str) -> dict[str, Any] | None:
        items = await self.list_all(filters={"tax_id": tax_id}, limit=1)
        return items[0] if items else None

    async def find_by_normalized_name(self, normalized_name: str) -> list[dict[str, Any]]:
        return await self.list_all(filters={"normalized_name": normalized_name.strip().lower()}, limit=50)


class PostgresEscalationRepository(PostgresEntityRepository):
    model_cls = EscalationRow
    indexed_columns = ("submission_id", "entity_id", "entity_type", "status", "priority", "assigned_to")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "submission_id": entity.get("submission_id"),
            "entity_id": entity.get("entity_id") or entity.get("submission_id"),
            "entity_type": entity.get("entity_type") or "submission",
            "status": str(entity.get("status") or "pending"),
            "priority": str(entity.get("priority") or "medium"),
            "assigned_to": entity.get("assigned_to"),
        }


class PostgresWorkItemRepository(PostgresEntityRepository):
    model_cls = WorkItemRow
    indexed_columns = ("item_type", "entity_id", "entity_type", "status", "priority", "assigned_to")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "item_type": str(entity.get("item_type") or "task"),
            "entity_id": entity.get("entity_id"),
            "entity_type": entity.get("entity_type"),
            "status": str(entity.get("status") or "open"),
            "priority": str(entity.get("priority") or "medium"),
            "assigned_to": entity.get("assigned_to"),
        }


class PostgresPolicyTransactionRepository(PostgresEntityRepository):
    model_cls = PolicyTransactionRow
    indexed_columns = ("policy_id", "transaction_type")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "policy_id": str(entity.get("policy_id") or ""),
            "transaction_type": str(entity.get("transaction_type") or "endorsement"),
            "effective_date": str(entity.get("effective_date") or ""),
            "premium_change": parse_decimal(entity.get("premium_change")) or 0,
        }


class PostgresLearningSignalRepository(PostgresEntityRepository):
    model_cls = LearningSignalRow
    indexed_columns = ("decision_id", "agent_id", "signal_type")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "decision_id": entity.get("decision_id"),
            "agent_id": entity.get("agent_id"),
            "signal_type": str(entity.get("signal_type") or "outcome"),
        }


class PostgresRenewalQueueRepository(PostgresEntityRepository):
    model_cls = RenewalQueueRow
    indexed_columns = ("policy_id", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "policy_id": str(entity.get("policy_id") or ""),
            "status": str(entity.get("status") or "queued"),
            "scheduled_for": parse_dt(entity.get("scheduled_for")),
        }


class PostgresGdprConsentRepository(PostgresEntityRepository):
    model_cls = GdprConsentRow
    indexed_columns = ("subject_id", "purpose", "granted")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "subject_id": str(entity.get("subject_id") or ""),
            "purpose": str(entity.get("purpose") or "underwriting"),
            "granted": bool(entity.get("granted", True)),
        }


class PostgresGdprErasureLogRepository(PostgresEntityRepository):
    model_cls = GdprErasureLogRow
    indexed_columns = ("subject_id", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "subject_id": str(entity.get("subject_id") or ""),
            "status": str(entity.get("status") or "completed"),
        }


class PostgresDocumentRepository(PostgresEntityRepository):
    model_cls = DocumentRow
    indexed_columns = ("storage_backend", "storage_key", "entity_type", "entity_id", "document_type")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "filename": str(entity.get("filename") or "unnamed"),
            "content_type": str(entity.get("content_type") or "application/octet-stream"),
            "size_bytes": int(entity.get("size_bytes") or 0),
            "storage_backend": str(entity.get("storage_backend") or "local_fs"),
            "storage_key": str(entity.get("storage_key") or ""),
            "entity_type": entity.get("entity_type"),
            "entity_id": entity.get("entity_id"),
            "document_type": entity.get("document_type"),
        }


class PostgresSubrogationRepository(PostgresEntityRepository):
    model_cls = SubrogationRow
    indexed_columns = ("claim_id", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "claim_id": str(entity.get("claim_id") or ""),
            "status": str(entity.get("status") or "identified"),
            "recovery_amount": parse_decimal(entity.get("recovery_amount")) or 0,
        }


class PostgresWorkflowExecutionRepository(PostgresEntityRepository):
    """Persists WorkflowExecution and its step checkpoints for restart & resume."""

    model_cls = WorkflowExecutionRow
    indexed_columns = ("workflow_name", "entity_id", "entity_type", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "workflow_name": str(entity.get("workflow_name") or ""),
            "entity_id": str(entity.get("entity_id") or ""),
            "entity_type": str(entity.get("entity_type") or ""),
            "status": str(entity.get("status") or "running"),
            "started_at": str(entity.get("started_at") or datetime.now(UTC).isoformat()),
            "completed_at": entity.get("completed_at"),
            "error": entity.get("error"),
        }

    async def save_execution(self, execution_dict: dict[str, Any]) -> dict[str, Any]:
        """Upsert a workflow execution and its step checkpoints atomically."""
        eid = str(execution_dict.get("id") or uuid4())
        payload = normalize_json_dict({**execution_dict, "id": eid})
        steps = list(payload.get("steps_completed", []))
        now = datetime.now(UTC)

        async with self._db.session() as sess:
            existing = (
                await sess.execute(select(WorkflowExecutionRow).where(WorkflowExecutionRow.id == eid))
            ).scalar_one_or_none()
            cols = self._extract_columns(payload)
            if existing is None:
                row = WorkflowExecutionRow(
                    id=eid,
                    version=1,
                    data=payload,
                    created_at=now,
                    updated_at=now,
                    **cols,
                )
                sess.add(row)
            else:
                existing.data = payload
                existing.version += 1
                existing.updated_at = now
                for k, v in cols.items():
                    setattr(existing, k, v)
                await sess.execute(delete(WorkflowStepExecutionRow).where(WorkflowStepExecutionRow.execution_id == eid))

            await sess.flush()
            for idx, step in enumerate(steps):
                conf = step.get("confidence")
                sess.add(
                    WorkflowStepExecutionRow(
                        id=f"{eid}:{idx}:{step.get('name', 'step')}",
                        execution_id=eid,
                        step_name=str(step.get("name") or f"step_{idx}"),
                        agent=str(step.get("agent") or ""),
                        status=str(step.get("status") or "completed"),
                        source=str(step.get("source") or ""),
                        confidence=float(conf) if conf is not None else None,
                        human_review_required=bool(step.get("human_review_required", False)),
                        payload=normalize_json_dict(step),
                    )
                )
            await sess.flush()
            return payload
