"""SQLAlchemy 2.0 ORM models for OpenInsure PostgreSQL persistence.

Covers:
1. All 11+ core insurance domain tables (submissions, policies + history,
   claims + history, products + normalized relations, billing, compliance
   decisions & audit events, reinsurance treaties/cessions/recoveries,
   actuarial reserves/triangles/rate adequacy, renewals, MGA authority/bordereaux).
2. All 11 previously in-memory service tables (parties, escalations,
   work_items, policy_transactions, learning_signals, renewal_queue,
   gdpr_consents, gdpr_erasure_logs, workflow_executions,
   workflow_step_executions, documents, claim_subrogations).
3. Eventing & RAG foundation tables (domain_events, outbox_events,
   inbox_events, knowledge_documents, knowledge_chunks).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Dialect-aware JSONB: uses native JSONB on PostgreSQL and JSON on SQLite (tests)
JSONBType = JSON().with_variant(JSONB(), "postgresql")


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for all OpenInsure ORM models."""


class EntityMixin:
    """Common columns for soft-deletable, optimistically-locked entities."""

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    data: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


# ---------------------------------------------------------------------------
# 1. Core Insurance Domain Tables
# ---------------------------------------------------------------------------


class SubmissionRow(EntityMixin, Base):
    __tablename__ = "submissions"
    __table_args__ = (
        CheckConstraint("quoted_premium IS NULL OR quoted_premium >= 0", name="CK_submissions_premium"),
        Index("ix_submissions_status_lob", "status", "line_of_business"),
    )

    submission_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="received", index=True)
    line_of_business: Mapped[str] = mapped_column(String(48), nullable=False, default="cyber", index=True)
    product_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    applicant_name: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    broker_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    quoted_premium: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)


class PolicyRow(EntityMixin, Base):
    __tablename__ = "policies"
    __table_args__ = (
        CheckConstraint("total_premium IS NULL OR total_premium >= 0", name="CK_policies_premium"),
        Index("ix_policies_status_product", "status", "product_id"),
    )

    policy_number: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)
    submission_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    product_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    policyholder_name: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="bound", index=True)
    line_of_business: Mapped[str] = mapped_column(String(48), nullable=False, default="cyber", index=True)
    effective_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expiration_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_premium: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)


class PolicyHistoryRow(Base):
    """Temporal history snapshots for policies (replaces SQL Server SYSTEM_VERSIONING)."""

    __tablename__ = "policies_history"
    __table_args__ = (Index("ix_policies_history_policy_valid", "policy_id", "valid_from", "valid_to"),)

    history_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    policy_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ClaimRow(EntityMixin, Base):
    __tablename__ = "claims"
    __table_args__ = (Index("ix_claims_policy_status", "policy_id", "status"),)

    claim_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    policy_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="reported", index=True)
    claim_type: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    severity: Mapped[str | None] = mapped_column(String(32), nullable=True)


class ClaimHistoryRow(Base):
    """Temporal history snapshots for claims."""

    __tablename__ = "claims_history"
    __table_args__ = (Index("ix_claims_history_claim_valid", "claim_id", "valid_from"),)

    history_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProductRow(EntityMixin, Base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("product_version >= 1", name="CK_products_version"),)

    code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    line_of_business: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    product_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    effective_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProductRelationRow(Base):
    """Normalized product relation entries (coverages, rating factors, appetite, authority, territories, forms)."""

    __tablename__ = "product_relations"
    __table_args__ = (Index("ix_product_relations_lookup", "product_id", "relation_type", "effective_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    relation_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    relation_key: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    effective_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expiration_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class BillingAccountRow(EntityMixin, Base):
    __tablename__ = "billing_accounts"
    __table_args__ = (UniqueConstraint("policy_id", name="UQ_billing_policy"),)

    policy_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    account_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)


class DecisionRecordRow(Base):
    """EU AI Act immutable decision record."""

    __tablename__ = "decision_records"
    __table_args__ = (Index("ix_decisions_entity_agent", "entity_type", "entity_id", "agent_id"),)

    decision_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    decision_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(128), nullable=True)
    human_oversight: Mapped[str | None] = mapped_column(String(32), nullable=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, index=True)


class AuditEventRow(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_entity_action", "entity_type", "entity_id", "action"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    action: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    actor: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, index=True)


class ReinsuranceTreatyRow(EntityMixin, Base):
    __tablename__ = "reinsurance_treaties"

    treaty_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    line_of_business: Mapped[str | None] = mapped_column(String(48), nullable=True)


class ReinsuranceCessionRow(EntityMixin, Base):
    __tablename__ = "reinsurance_cessions"

    treaty_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    policy_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")


class ReinsuranceRecoveryRow(EntityMixin, Base):
    __tablename__ = "reinsurance_recoveries"

    treaty_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    claim_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")


class ActuarialReserveRow(EntityMixin, Base):
    __tablename__ = "actuarial_reserves"
    __table_args__ = (CheckConstraint("amount IS NULL OR amount >= 0", name="CK_reserves_amount"),)

    line_of_business: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    amount: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)


class LossTriangleRow(EntityMixin, Base):
    __tablename__ = "loss_triangles"

    line_of_business: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    triangle_type: Mapped[str | None] = mapped_column(String(48), nullable=True)


class RateAdequacyRow(EntityMixin, Base):
    __tablename__ = "rate_adequacy_analyses"

    line_of_business: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    product_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class RenewalRow(EntityMixin, Base):
    __tablename__ = "renewals"

    policy_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)


class MGAAuthorityRow(EntityMixin, Base):
    __tablename__ = "mga_authorities"

    mga_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)


class MGABordereauRow(EntityMixin, Base):
    __tablename__ = "mga_bordereaux"

    mga_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    period: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="submitted")


# ---------------------------------------------------------------------------
# 2. Previously In-Memory Services (11 Persistent Tables)
# ---------------------------------------------------------------------------


class PartyRow(EntityMixin, Base):
    __tablename__ = "parties"
    __table_args__ = (Index("ix_parties_name_tax", "normalized_name", "tax_id"),)

    name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    party_type: Mapped[str] = mapped_column(String(48), nullable=False, default="organization")
    tax_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    domain: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)


class EscalationRow(EntityMixin, Base):
    __tablename__ = "escalations"
    __table_args__ = (Index("ix_escalations_status_priority", "status", "priority"),)

    submission_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    entity_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    priority: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    assigned_to: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)


class WorkItemRow(EntityMixin, Base):
    __tablename__ = "work_items"
    __table_args__ = (Index("ix_work_items_status_assignee", "status", "assigned_to"),)

    item_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    entity_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open", index=True)
    priority: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    assigned_to: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)


class PolicyTransactionRow(EntityMixin, Base):
    __tablename__ = "policy_transactions"
    __table_args__ = (Index("ix_policy_tx_policy_created", "policy_id", "created_at"),)

    policy_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    transaction_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    effective_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    premium_change: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)


class LearningSignalRow(EntityMixin, Base):
    __tablename__ = "learning_signals"

    decision_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    agent_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    signal_type: Mapped[str] = mapped_column(String(48), nullable=False, default="outcome", index=True)


class RenewalQueueRow(EntityMixin, Base):
    __tablename__ = "renewal_queue"

    policy_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class GdprConsentRow(EntityMixin, Base):
    __tablename__ = "gdpr_consents"

    subject_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class GdprErasureLogRow(EntityMixin, Base):
    __tablename__ = "gdpr_erasure_logs"

    subject_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")


class WorkflowExecutionRow(EntityMixin, Base):
    __tablename__ = "workflow_executions"
    __table_args__ = (Index("ix_wf_exec_entity_status", "entity_type", "entity_id", "status"),)

    workflow_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running", index=True)
    started_at: Mapped[str] = mapped_column(String(64), nullable=False)
    completed_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class WorkflowStepExecutionRow(Base):
    __tablename__ = "workflow_step_executions"
    __table_args__ = (Index("ix_wf_steps_exec", "execution_id", "step_name"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    execution_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("workflow_executions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_name: Mapped[str] = mapped_column(String(128), nullable=False)
    agent: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    human_review_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class DocumentRow(EntityMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_entity", "entity_type", "entity_id"),)

    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False, default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    storage_backend: Mapped[str] = mapped_column(String(32), nullable=False, default="local_fs")
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    entity_type: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    document_type: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class SubrogationRow(EntityMixin, Base):
    __tablename__ = "claim_subrogations"

    claim_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="identified", index=True)
    recovery_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)


# ---------------------------------------------------------------------------
# 3. Eventing (Outbox / Inbox / Event Store) & RAG Foundation Tables
# ---------------------------------------------------------------------------


class DomainEventRow(Base):
    __tablename__ = "domain_events"
    __table_args__ = (Index("ix_domain_events_subject_seq", "subject", "sequence_id"),)

    sequence_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now, index=True)


class OutboxEventRow(Base):
    """Transactional Outbox table for guaranteed RabbitMQ publishing."""

    __tablename__ = "outbox_events"
    __table_args__ = (Index("ix_outbox_status_next", "status", "next_attempt_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    routing_key: Mapped[str] = mapped_column(String(128), nullable=False)
    subject: Mapped[str] = mapped_column(String(256), nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class InboxEventRow(Base):
    """Consumer-side idempotency log (Inbox pattern)."""

    __tablename__ = "inbox_events"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    consumer_name: Mapped[str] = mapped_column(String(128), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class KnowledgeDocumentRow(EntityMixin, Base):
    """Structured knowledge document (replaces Azure Cosmos DB NoSQL container)."""

    __tablename__ = "knowledge_documents"
    __table_args__ = (Index("ix_knowledge_category_lob", "category", "line_of_business"),)

    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    line_of_business: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    source_ref: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")


class KnowledgeChunkRow(Base):
    """Chunked knowledge text + embedding vector (for pgvector + FTS hybrid RAG)."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (Index("ix_knowledge_chunks_doc", "document_id", "chunk_index"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False, default=dict)
    embedding: Mapped[list[float] | None] = mapped_column(JSONBType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
