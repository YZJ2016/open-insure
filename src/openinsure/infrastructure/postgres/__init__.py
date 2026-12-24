"""PostgreSQL persistence package (SQLAlchemy 2.x Async + Alembic)."""

from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter

__all__ = ["PostgresDatabaseAdapter"]
