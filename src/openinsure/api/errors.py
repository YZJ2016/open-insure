"""Standardized error response model for OpenInsure API."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from openinsure.i18n import get_locale, t


class ErrorDetail(BaseModel):
    """Additional detail for structured error context."""

    resource_type: str | None = None
    resource_id: str | None = None
    field: str | None = None
    reason: str | None = None


class ErrorResponse(BaseModel):
    """Consistent error response returned by all API endpoints.

    Every error includes a unique ``request_id`` for tracing
    and a machine-readable ``code`` alongside the human-readable message.
    """

    error: str = Field(..., description="Human-readable error message")
    code: str = Field(..., description="Machine-readable error code (e.g. NOT_FOUND)")
    request_id: str = Field(default_factory=lambda: str(uuid4()), description="Unique request ID for tracing")
    detail: ErrorDetail | None = Field(default=None, description="Additional structured context")


def make_error(
    error: str,
    code: str,
    *,
    request_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    field: str | None = None,
    reason: str | None = None,
    error_key: str | None = None,
    locale: str | None = None,
    **format_kwargs: Any,
) -> dict[str, Any]:
    """Build an error response dict suitable for JSONResponse content.

    Keeps ``code`` as an immutable machine-readable identifier while localizing
    the human-readable ``error`` message when ``error_key`` is supplied or when
    the active locale is non-English and a catalog entry matches ``code``/``reason``.
    """
    active_locale = locale or get_locale()
    localized_error = error
    if error_key:
        translated = t(error_key, locale=active_locale, **format_kwargs)
        if translated != error_key:
            localized_error = translated
    elif active_locale != "en":
        # Check constraint-specific key first, then standard error code key
        if reason:
            constraint_key = f"constraints.{reason}"
            translated = t(constraint_key, locale=active_locale)
            if translated != constraint_key:
                localized_error = translated
        if localized_error == error:
            code_key = f"errors.{code.lower()}"
            translated = t(code_key, locale=active_locale, resource=resource_type or "")
            if translated != code_key:
                localized_error = translated

    detail = None
    if any(v is not None for v in (resource_type, resource_id, field, reason)):
        detail = ErrorDetail(
            resource_type=resource_type,
            resource_id=resource_id,
            field=field,
            reason=reason,
        )
    resp = ErrorResponse(
        error=localized_error,
        code=code,
        request_id=request_id or str(uuid4()),
        detail=detail,
    )
    return resp.model_dump(exclude_none=True)
