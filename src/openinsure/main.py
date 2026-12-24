"""OpenInsure — AI-Native Insurance Platform API."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from openinsure.api.errors import make_error
from openinsure.api.router import api_router
from openinsure.config import get_settings
from openinsure.domain.exceptions import DomainError
from openinsure.i18n import get_locale, localize_http_detail
from openinsure.infrastructure.exceptions import (
    DatabaseIntegrityError,
    get_optional_pyodbc_integrity_error,
    parse_constraint_name,
)
from openinsure.infrastructure.observability import configure_observability
from openinsure.infrastructure.repository import IntegrityConstraintError
from openinsure.logging import redact_pii_processor
from openinsure.rate_limit import limiter

# Configure structlog with PII redaction processor
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        redact_pii_processor,
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    logger_factory=structlog.PrintLoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

openapi_tags = [
    {"name": "submissions", "description": "Insurance submission intake and processing pipeline"},
    {"name": "policies", "description": "Policy administration — bind, endorse, renew, cancel"},
    {"name": "claims", "description": "Claims management — FNOL, reserves, payments, closure"},
    {"name": "billing", "description": "Billing accounts, invoices, and payment recording"},
    {"name": "compliance", "description": "AI decision audit, bias monitoring, EU AI Act compliance"},
    {"name": "knowledge", "description": "Insurance knowledge graph — guidelines, rules, precedents"},
    {"name": "reinsurance", "description": "Reinsurance treaties, cessions, recoveries (carrier-only)"},
    {"name": "actuarial", "description": "Reserves, loss triangles, IBNR, rate adequacy (carrier-only)"},
    {"name": "renewals", "description": "Policy renewal identification, terms generation, processing"},
    {"name": "mga-oversight", "description": "MGA authority tracking, bordereaux, compliance (carrier-only)"},
    {"name": "finance", "description": "Financial summary, cash flow, commissions, reconciliation"},
    {"name": "analytics", "description": "Underwriting, claims, and AI-powered portfolio analytics"},
    {"name": "demo", "description": "Live demo endpoints for showcasing the full platform"},
    {"name": "health", "description": "Health and readiness probes"},
]


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        settings.validate_provider_requirements()
        logger.info("openinsure.startup", version=settings.app_version)
        logger.info(
            "openinsure.providers",
            storage_mode=settings.storage_mode,
            database=settings.resolved_database_provider,
            agent_runtime=settings.resolved_agent_runtime,
            llm=settings.resolved_llm_provider,
            knowledge=settings.resolved_knowledge_provider,
            storage=settings.resolved_storage_provider,
            ocr=settings.resolved_ocr_provider,
            event_bus=settings.resolved_event_bus_provider,
            auth=settings.resolved_auth_provider,
            observability=settings.resolved_observability_provider,
        )

        # Auto-apply SQL migrations on startup when Azure SQL is configured
        if settings.resolved_database_provider == "azure_sql" and settings.sql_connection_string:
            try:
                from openinsure.infrastructure.auto_migrate import apply_pending_migrations

                applied = await apply_pending_migrations()
                if applied:
                    logger.info("openinsure.migrations", applied=applied)
                else:
                    logger.info("openinsure.migrations", status="up-to-date")
            except Exception as exc:
                logger.warning("openinsure.migrations.failed", error=str(exc))

        # Auto-create PostgreSQL tables on startup when auto_migrate is enabled
        if settings.resolved_database_provider == "postgresql" and settings.auto_migrate:
            try:
                from openinsure.infrastructure.factory import get_postgres_database_adapter

                pg_db = get_postgres_database_adapter()
                if pg_db is not None:
                    await pg_db.create_all_tables()
                    logger.info("openinsure.postgres.schema", status="ready")
            except Exception as exc:
                logger.warning("openinsure.postgres.schema_failed", error=str(exc))

        # Seed sample data when (debug + memory) or explicitly enabled via OPENINSURE_SEED_SAMPLE_DATA=true.
        # Idempotent: only seeds when there are no existing submissions/policies
        # (InMemoryProductRepository pre-loads catalog products on init, so submissions/policies are the reliable guard).
        should_seed = (settings.debug and settings.resolved_database_provider == "memory") or settings.seed_sample_data
        if should_seed:
            try:
                from openinsure.infrastructure.factory import (
                    get_policy_repository,
                    get_submission_repository,
                )

                existing_subs = await get_submission_repository().count()
                existing_policies = await get_policy_repository().count()
                if existing_subs == 0 and existing_policies == 0:
                    from openinsure.infrastructure.seed_data import seed_sample_data

                    await seed_sample_data()
                    logger.info(
                        "openinsure.seed_data",
                        status="loaded",
                        database=settings.resolved_database_provider,
                    )
                else:
                    logger.info(
                        "openinsure.seed_data",
                        status="skipped_not_empty",
                        submissions=existing_subs,
                        policies=existing_policies,
                    )
            except Exception as exc:
                logger.warning("openinsure.seed_data.failed", error=str(exc))

        # Always populate the in-memory escalation queue from existing repo data,
        # since it isn't persisted across restarts regardless of storage mode.
        from openinsure.services.escalation import _escalation_queue

        if not _escalation_queue:
            try:
                from openinsure.infrastructure.factory import get_submission_repository
                from openinsure.infrastructure.seed_data import (
                    _rng,
                    _sample_decision_records,
                    _sample_escalations,
                )

                _sub_repo = get_submission_repository()
                _subs = await _sub_repo.list_all(limit=5000)
                if _subs:
                    _rng.seed(42)
                    _decs = _sample_decision_records(_subs)
                    _escs = _sample_escalations(_subs, _decs)
                    _escalation_queue.extend(_escs)
                    logger.info("openinsure.escalations.seeded", count=len(_escs))
            except Exception:
                logger.warning("openinsure.escalations.seed_failed", exc_info=True)

        yield

        if settings.resolved_database_provider == "postgresql":
            try:
                from openinsure.infrastructure.factory import get_postgres_database_adapter

                pg_db = get_postgres_database_adapter()
                if pg_db is not None:
                    await pg_db.dispose()
            except Exception:
                logger.warning("openinsure.postgres.dispose_failed", exc_info=True)

        logger.info("openinsure.shutdown")

    app = FastAPI(
        title="OpenInsure API",
        description=(
            "AI-native open-source core insurance platform. Agents-first architecture for cyber insurance operations."
        ),
        version=settings.app_version,
        openapi_tags=openapi_tags,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # Rate limiting — configured via settings
    limiter.default_limits = [f"{settings.rate_limit_per_minute}/minute"]
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    # CORS middleware — environment-aware origin list (no wildcard)
    allowed_origins: list[str] = []
    # In production, set OPENINSURE_CORS_ORIGINS to the dashboard URL (required)
    if hasattr(settings, "cors_origins") and settings.cors_origins:
        allowed_origins.extend(settings.cors_origins.split(","))
    # Local development origins — only when no production origins are configured
    if not allowed_origins or settings.debug:
        allowed_origins.extend(["http://localhost:3000", "http://127.0.0.1:3000"])
    if settings.debug:
        allowed_origins.append("http://localhost:8000")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Rate-limiting middleware (must be added after CORS so CORS headers are included in 429 responses)
    from slowapi.middleware import SlowAPIMiddleware

    app.add_middleware(SlowAPIMiddleware)

    # -- Constraint-violation handlers (issues #162, #163) -------------------

    # Map constraint names to user-friendly messages
    constraint_messages: dict[str, str] = {
        # CHECK constraints (issue #162 → 422)
        "CK_policies_dates": "Effective date must be on or before expiration date",
        "CK_treaties_dates": "Effective date must be on or before expiration date",
        "CK_policies_premium": "Total premium must not be negative",
        "CK_reserves_amount": "Reserve amount must not be negative",
        "CK_payments_amount": "Payment amount must not be negative",
        "CK_invoices_amount": "Invoice amount must not be negative",
        "CK_submissions_premium": "Quoted premium must not be negative",
        "CK_products_version": "Product version must be at least 1",
        # UNIQUE constraints (issue #163 → 409)
        "UQ_policies_active_insured_product": "Active policy already exists for this insured and product",
        "UQ_billing_policy": "A billing account already exists for this policy",
        "UQ_renewal_active": "An active renewal already exists for this policy",
    }

    async def _handle_integrity_violation(
        request: Request,
        error_msg: str,
        *,
        constraint: str | None = None,
        is_unique_hint: bool = False,
        is_check_hint: bool = False,
    ) -> JSONResponse:
        request_id = str(uuid4())
        resolved_constraint = constraint or parse_constraint_name(error_msg)
        friendly = constraint_messages.get(resolved_constraint or "", "")

        logger.warning(
            "constraint_violation",
            path=request.url.path,
            constraint=resolved_constraint,
            request_id=request_id,
        )

        # CHECK constraint violations → 422; UNIQUE violations → 409
        is_unique = is_unique_hint or bool(resolved_constraint and resolved_constraint.startswith("UQ_"))
        is_check = is_check_hint or bool(resolved_constraint and resolved_constraint.startswith("CK_"))

        if is_unique:
            return JSONResponse(
                status_code=409,
                content=make_error(
                    error=friendly or "Duplicate record violates uniqueness constraint",
                    code="CONFLICT",
                    request_id=request_id,
                    reason=resolved_constraint,
                ),
            )
        if is_check:
            return JSONResponse(
                status_code=422,
                content=make_error(
                    error=friendly or "Value violates a business validation rule",
                    code="VALIDATION_ERROR",
                    request_id=request_id,
                    reason=resolved_constraint,
                ),
            )
        # Fallback for other integrity errors (FK violations, etc.)
        return JSONResponse(
            status_code=422,
            content=make_error(
                error=friendly or "Data integrity constraint violated",
                code="INTEGRITY_ERROR",
                request_id=request_id,
                reason=resolved_constraint,
            ),
        )

    @app.exception_handler(DatabaseIntegrityError)
    async def _db_integrity_error_handler(request: Request, exc: DatabaseIntegrityError) -> JSONResponse:
        return await _handle_integrity_violation(
            request,
            str(exc),
            constraint=exc.constraint,
            is_unique_hint=exc.is_unique,
            is_check_hint=exc.is_check,
        )

    _pyodbc_integrity_err = get_optional_pyodbc_integrity_error()
    if _pyodbc_integrity_err is not None:

        @app.exception_handler(_pyodbc_integrity_err)
        async def _pyodbc_integrity_error_handler(request: Request, exc: Exception) -> JSONResponse:
            return await _handle_integrity_violation(request, str(exc))

    @app.exception_handler(IntegrityConstraintError)
    async def _fk_restrict_handler(request: Request, exc: IntegrityConstraintError) -> JSONResponse:
        request_id = str(uuid4())
        logger.warning(
            "delete_blocked_by_fk",
            path=request.url.path,
            detail=str(exc),
            request_id=request_id,
        )
        return JSONResponse(
            status_code=409,
            content=make_error(
                error=str(exc),
                code="CONFLICT",
                request_id=request_id,
                reason="FK_RESTRICT",
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        headers = dict(exc.headers) if exc.headers else {}
        headers.setdefault("Content-Language", get_locale())
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": localize_http_detail(exc.detail)},
            headers=headers,
        )

    @app.exception_handler(DomainError)
    async def _domain_exception_handler(request: Request, exc: DomainError) -> JSONResponse:
        request_id = str(uuid4())
        logger.warning(
            "domain_exception",
            path=request.url.path,
            error=str(exc),
            code=exc.code,
            request_id=request_id,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=make_error(
                error=str(exc),
                code=exc.code,
                request_id=request_id,
                resource_type=exc.details.get("resource_type"),
                resource_id=exc.details.get("resource_id"),
                reason=exc.details.get("reason"),
            ),
        )

    @app.exception_handler(Exception)
    async def _global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = str(uuid4())
        logger.error(
            "unhandled_exception",
            path=request.url.path,
            error=str(exc),
            error_type=type(exc).__name__,
            request_id=request_id,
        )
        if settings.debug:
            return JSONResponse(
                status_code=500,
                content=make_error(
                    error=str(exc),
                    code="INTERNAL_ERROR",
                    request_id=request_id,
                    reason=type(exc).__name__,
                ),
            )
        return JSONResponse(
            status_code=500,
            content=make_error(
                error="Internal server error",
                code="INTERNAL_ERROR",
                request_id=request_id,
            ),
        )

    # Broker scope enforcement — extracted to middleware.py (#243, #295)
    from openinsure.middleware import attach_locale_context, enforce_broker_scope

    app.middleware("http")(enforce_broker_scope)
    # Locale context middleware runs outermost so downstream middleware/handlers see the active locale
    app.middleware("http")(attach_locale_context)

    # Include API router
    app.include_router(api_router)

    # Observability (OpenTelemetry OTLP or optional Azure Monitor)
    configure_observability(app, settings)

    return app


app = create_app()
