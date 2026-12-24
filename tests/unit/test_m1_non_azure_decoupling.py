"""Unit tests for M1: non-Azure configuration, decoupling, observability, Nginx, and workflow P0 fixes."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from pydantic import ValidationError

from openinsure.config import Settings
from openinsure.infrastructure.exceptions import DatabaseIntegrityError, parse_constraint_name
from openinsure.infrastructure.observability import configure_observability
from openinsure.services.workflow_engine import _extract_step_error, execute_workflow

# ---------------------------------------------------------------------------
# Settings & provider resolution
# ---------------------------------------------------------------------------


class TestProviderSettings:
    """Verify component-level provider resolution and backward compatibility."""

    def test_memory_mode_defaults(self) -> None:
        s = Settings(storage_mode="memory")
        assert s.resolved_database_provider == "memory"
        assert s.resolved_knowledge_provider == "memory"
        assert s.resolved_storage_provider == "memory"
        assert s.resolved_event_bus_provider == "memory"
        assert s.resolved_ocr_provider == "local_text"
        assert s.resolved_observability_provider == "none"

    def test_azure_mode_defaults(self) -> None:
        s = Settings(storage_mode="azure")
        assert s.resolved_database_provider == "azure_sql"
        assert s.resolved_knowledge_provider == "azure"
        assert s.resolved_storage_provider == "azure_blob"
        assert s.resolved_event_bus_provider == "azure"
        assert s.resolved_agent_runtime == "foundry"
        assert s.resolved_llm_provider == "foundry"

    def test_selfhosted_mode_defaults(self) -> None:
        s = Settings(
            storage_mode="selfhosted",
            s3_endpoint_url="http://minio:9000",
            rabbitmq_url="amqp://guest:guest@rabbitmq:5672/",
            ocr_endpoint_url="http://ocr:8080/ocr",
            otel_exporter_otlp_endpoint="http://otel:4318/v1/traces",
        )
        assert s.resolved_database_provider == "postgresql"
        assert s.resolved_knowledge_provider == "pgvector"
        assert s.resolved_storage_provider == "minio"
        assert s.resolved_event_bus_provider == "rabbitmq"
        assert s.resolved_agent_runtime == "local"
        assert s.resolved_llm_provider == "openai_compatible"
        assert s.resolved_ocr_provider == "http"
        assert s.resolved_observability_provider == "otlp"

    def test_component_override_wins_over_storage_mode(self) -> None:
        s = Settings(
            storage_mode="azure",
            database_provider="postgresql",
            llm_provider="openai_compatible",
            agent_runtime="local",
            storage_provider="local_fs",
        )
        assert s.resolved_database_provider == "postgresql"
        assert s.resolved_llm_provider == "openai_compatible"
        assert s.resolved_agent_runtime == "local"
        assert s.resolved_storage_provider == "local_fs"
        # Unspecified component still derives from storage_mode
        assert s.resolved_knowledge_provider == "azure"

    def test_invalid_provider_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Settings(database_provider="invalid_db")

    def test_strict_validation_rejects_missing_urls(self) -> None:
        s = Settings(storage_mode="selfhosted", debug=False)
        with pytest.raises(ValueError, match="OPENINSURE_POSTGRES_URL"):
            s.validate_provider_requirements()

    def test_strict_validation_passes_when_configured(self) -> None:
        s = Settings(
            storage_mode="selfhosted",
            debug=False,
            postgres_url="postgresql+asyncpg://user:pass@localhost:5432/openinsure",
            llm_base_url="http://localhost:8001/v1",
        )
        s.validate_provider_requirements()


# ---------------------------------------------------------------------------
# Backend-agnostic DB exceptions & observability
# ---------------------------------------------------------------------------


class TestInfrastructureDecoupling:
    """Verify DB exception abstraction and observability configuration."""

    def test_parse_constraint_name_sqlserver_and_postgres(self) -> None:
        assert parse_constraint_name("Violation of UNIQUE KEY constraint 'UQ_billing_policy'.") == "UQ_billing_policy"
        assert (
            parse_constraint_name('duplicate key value violates unique constraint "UQ_renewal_active"')
            == "UQ_renewal_active"
        )
        assert parse_constraint_name("Cannot insert duplicate key row with unique index 'UQ_idx_foo'") == "UQ_idx_foo"

    def test_database_integrity_error_classification(self) -> None:
        uq = DatabaseIntegrityError("duplicate key violates constraint 'UQ_billing_policy'")
        assert uq.constraint == "UQ_billing_policy"
        assert uq.is_unique is True
        assert uq.is_check is False

        ck = DatabaseIntegrityError("new row violates check constraint 'CK_policies_premium'")
        assert ck.constraint == "CK_policies_premium"
        assert ck.is_check is True
        assert ck.is_unique is False

    def test_observability_none_by_default(self) -> None:
        app = FastAPI()
        s = Settings(storage_mode="memory")
        assert configure_observability(app, s) == "none"

    def test_observability_otlp_missing_endpoint_falls_back_gracefully(self) -> None:
        app = FastAPI()
        s = Settings(observability_provider="otlp", otel_exporter_otlp_endpoint="")
        assert configure_observability(app, s) == "none"


# ---------------------------------------------------------------------------
# Workflow engine P0 bug fixes
# ---------------------------------------------------------------------------


class TestExtractStepError:
    """Unit tests for _extract_step_error."""

    def test_extract_step_error_variants(self) -> None:
        assert _extract_step_error({"_error": "boom"}) == "boom"
        assert _extract_step_error({"error": "Foundry not available", "response": {}, "source": "fallback"}) == (
            "Foundry not available"
        )
        assert _extract_step_error({"response": {"parse_error": True}, "source": "foundry"}) is not None
        assert _extract_step_error({"response": {}, "source": "fallback"}) is not None
        assert _extract_step_error({"response": {"ok": True}, "source": "foundry"}) is None


@pytest.mark.asyncio
class TestWorkflowEngineP0Fixes:
    """Ensure Foundry/LLM error envelopes and empty fallbacks never mark steps completed."""

    @patch("openinsure.services.workflow_engine.publish_domain_event", new_callable=AsyncMock)
    @patch("openinsure.services.workflow_engine.get_foundry_client")
    async def test_foundry_error_key_fails_required_step(
        self,
        mock_get_fc: MagicMock,
        mock_event: AsyncMock,
    ) -> None:
        mock_fc = MagicMock()
        mock_fc.invoke = AsyncMock(
            return_value={
                "response": {},
                "source": "fallback",
                "raw": "",
                "execution_time_ms": 0,
                "error": "Foundry not available",
            }
        )
        mock_get_fc.return_value = mock_fc

        execution = await execute_workflow("claims_assessment", "clm-err", "claim", {"id": "clm-err"})
        assert execution.status == "failed"
        assert "Foundry not available" in (execution.error or "")

    @patch("openinsure.services.workflow_engine.publish_domain_event", new_callable=AsyncMock)
    @patch("openinsure.services.workflow_engine.get_foundry_client")
    async def test_parse_error_fails_required_step(
        self,
        mock_get_fc: MagicMock,
        mock_event: AsyncMock,
    ) -> None:
        mock_fc = MagicMock()
        mock_fc.invoke = AsyncMock(
            return_value={
                "response": {"parse_error": True, "raw": "not json"},
                "source": "foundry",
                "raw": "not json",
            }
        )
        mock_get_fc.return_value = mock_fc

        execution = await execute_workflow("claims_assessment", "clm-parse", "claim", {"id": "clm-parse"})
        assert execution.status == "failed"
        assert "JSON parsing" in (execution.error or "")

    @patch("openinsure.services.workflow_engine.publish_domain_event", new_callable=AsyncMock)
    @patch("openinsure.services.workflow_engine.get_foundry_client")
    async def test_missing_confidence_not_fabricated_as_0_8(
        self,
        mock_get_fc: MagicMock,
        mock_event: AsyncMock,
    ) -> None:
        mock_fc = MagicMock()

        async def _invoke(_agent: str, _msg: str) -> dict[str, Any]:
            return {"response": {"compliant": True, "issues": []}, "source": "foundry", "raw": "{}"}

        mock_fc.invoke = AsyncMock(side_effect=_invoke)
        mock_get_fc.return_value = mock_fc

        execution = await execute_workflow("claims_assessment", "clm-noconf", "claim", {"id": "clm-noconf"})
        assert execution.status == "completed"
        for step in execution.steps_completed:
            assert step["confidence"] is None


# ---------------------------------------------------------------------------
# Nginx config hardening
# ---------------------------------------------------------------------------


class TestNginxDecoupling:
    """Verify dashboard/nginx.conf has no hardcoded Azure Container Apps URL."""

    def test_nginx_uses_env_var_and_forwards_authorization(self) -> None:
        repo_root = Path(__file__).resolve().parents[2]
        nginx_conf = (repo_root / "dashboard" / "nginx.conf").read_text(encoding="utf-8")
        assert "azurecontainerapps.io" not in nginx_conf
        assert "${OPENINSURE_BACKEND_URL}" in nginx_conf
        assert "proxy_set_header Authorization $http_authorization;" in nginx_conf
