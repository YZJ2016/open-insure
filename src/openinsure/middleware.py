"""HTTP middleware for OpenInsure.

Extracted from ``main.py`` to keep the app entry-point thin.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog
from fastapi.responses import JSONResponse

from openinsure.i18n import normalize_locale, parse_accept_language, reset_locale, set_locale, t

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from fastapi import Request
    from starlette.responses import Response

logger = structlog.get_logger(__name__)


async def attach_locale_context(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Resolve request locale from ``?lang=`` or ``Accept-Language`` and bind it to ContextVar."""
    lang_param = request.query_params.get("lang")
    if lang_param:
        locale = normalize_locale(lang_param)
    else:
        locale = parse_accept_language(request.headers.get("accept-language"))

    token = set_locale(locale)
    try:
        response = await call_next(request)
        response.headers["Content-Language"] = locale
        return response
    finally:
        reset_locale(token)


async def enforce_broker_scope(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Block broker users from internal API endpoints (RBAC enforcement).

    Broker-role users may only access ``/api/v1/broker/*`` and
    ``/api/v1/products`` endpoints.  All other ``/api/v1/*`` paths are
    forbidden.  Detection works via the ``X-User-Role`` dev header *and*
    JWT bearer-token claims (production).
    """
    path = request.url.path
    if not path.startswith("/api/v1/"):
        return await call_next(request)

    # Endpoints the broker role is allowed to reach
    broker_allowed = ("/api/v1/broker", "/api/v1/products")
    if any(path.startswith(p) for p in broker_allowed):
        return await call_next(request)

    # Detect broker from dev-mode header (always sent by dashboard)
    is_broker = request.headers.get("x-user-role", "").lower() == "broker"

    # Also detect broker from JWT bearer token claims (production)
    if not is_broker:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            try:
                import base64 as _b64
                import json as _json

                payload_b64 = auth_header[7:].split(".")[1]
                payload_b64 += "=" * (-len(payload_b64) % 4)
                claims = _json.loads(_b64.urlsafe_b64decode(payload_b64))
                roles = claims.get("roles", [])
                is_broker = "openinsure-broker" in roles
            except Exception:  # noqa: S110
                pass

    if is_broker:
        logger.warning(
            "broker_access_denied",
            path=path,
            msg="Broker attempted to access internal endpoint",
        )
        return JSONResponse(
            status_code=403,
            content={
                "error": t("errors.broker_scope_violation"),
                "code": "BROKER_SCOPE_VIOLATION",
            },
        )

    return await call_next(request)
