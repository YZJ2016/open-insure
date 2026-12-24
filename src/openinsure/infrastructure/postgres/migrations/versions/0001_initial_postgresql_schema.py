"""Initial full PostgreSQL schema (core insurance, 11 persisted services, outbox/inbox, pgvector RAG).

Revision ID: 0001_initial_pg
Revises:
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

from openinsure.infrastructure.postgres.models import Base

revision = "0001_initial_pg"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"

    if is_pg:
        # Enable pgvector extension when available on the PostgreSQL server
        op.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

    Base.metadata.create_all(bind=bind, checkfirst=True)

    if is_pg:
        # Full-text search GIN index for hybrid RAG retrieval
        op.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_fts "
                "ON knowledge_chunks USING gin (to_tsvector('english', content))"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)
