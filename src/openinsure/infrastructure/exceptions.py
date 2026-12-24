"""Backend-agnostic infrastructure exceptions.

Decouples the API and service layers from database-driver-specific exception
types such as ``pyodbc.IntegrityError`` or ``asyncpg.UniqueViolationError``.
"""

from __future__ import annotations

import re


class InfrastructureError(Exception):
    """Base exception for infrastructure-layer failures."""


class ProviderNotConfiguredError(InfrastructureError):
    """Raised when a selected provider is missing mandatory configuration."""


class ProviderDependencyMissingError(ImportError):
    """Raised when an optional provider package is not installed."""


class DatabaseError(InfrastructureError):
    """Base exception for relational database errors."""


class DatabaseConnectionError(DatabaseError):
    """Raised when a database connection cannot be established."""


class DatabaseConcurrencyError(DatabaseError):
    """Raised on optimistic-locking version mismatch."""


class DatabaseIntegrityError(DatabaseError):
    """Raised on UNIQUE, CHECK, or FOREIGN KEY constraint violations."""

    def __init__(
        self,
        message: str,
        *,
        constraint: str | None = None,
        is_unique: bool = False,
        is_check: bool = False,
        is_foreign_key: bool = False,
    ) -> None:
        super().__init__(message)
        self.constraint = constraint or parse_constraint_name(message)
        self.is_unique = is_unique or bool(self.constraint and self.constraint.upper().startswith("UQ_"))
        self.is_check = is_check or bool(self.constraint and self.constraint.upper().startswith("CK_"))
        self.is_foreign_key = is_foreign_key or bool(self.constraint and self.constraint.upper().startswith("FK_"))


def parse_constraint_name(error_msg: str) -> str | None:
    """Extract constraint or unique-index name from SQL Server or PostgreSQL error text."""
    match = re.search(r"constraint ['\"]?(\w+)['\"]?", error_msg, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r"index ['\"]?(\w+)['\"]?", error_msg, re.IGNORECASE)
    return match.group(1) if match else None


def get_optional_pyodbc_integrity_error() -> type[Exception] | None:
    """Return ``pyodbc.IntegrityError`` if ``pyodbc`` is installed, else ``None``."""
    try:
        import pyodbc

        return pyodbc.IntegrityError  # type: ignore[no-any-return]
    except ImportError:
        return None
