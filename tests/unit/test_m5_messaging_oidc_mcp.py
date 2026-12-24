"""Tests for M5: RabbitMQ Outbox/Inbox, Standard OIDC Discovery, MCP auth/params, and selfhosted compose."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
import yaml

from openinsure.config import Settings
from openinsure.infrastructure.factory import clear_factory_caches, get_event_bus
from openinsure.infrastructure.messaging import EventBus, OutboxManager, RabbitMQEventBus
from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter
from openinsure.infrastructure.postgres.repositories import PostgresPolicyRepository
from openinsure.mcp import server as mcp_server
from openinsure.rbac.auth import _resolve_jwks_uri, extract_roles_from_claims


class _FakeEventBus(EventBus):
    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.published: list[dict[str, Any]] = []

    async def publish(
        self,
        event_type: str,
        subject: str,
        data: dict[str, Any],
        *,
        event_id: str | None = None,
        correlation_id: str | None = None,
    ) -> None:
        if self.should_fail:
            raise ConnectionError("RabbitMQ broker unreachable")
        self.published.append(
            {
                "id": event_id,
                "event_type": event_type,
                "subject": subject,
                "data": data,
                "correlation_id": correlation_id,
            }
        )

    async def subscribe(self, routing_pattern: str, handler: Any, *, queue_name: str | None = None) -> None:
        _ = (routing_pattern, handler, queue_name)

    async def close(self) -> None:
        pass


@pytest.fixture
async def pg_db() -> PostgresDatabaseAdapter:
    db = PostgresDatabaseAdapter("sqlite+aiosqlite:///:memory:")
    await db.create_all_tables()
    yield db
    await db.dispose()


# ---------------------------------------------------------------------------
# Transactional Outbox & Inbox Idempotency
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestOutboxAndInbox:
    async def test_transactional_outbox_publish_retry_and_dead_letter(self, pg_db: PostgresDatabaseAdapter) -> None:
        outbox = OutboxManager(pg_db)
        pol_repo = PostgresPolicyRepository(pg_db)

        # Atomic business write + outbox enqueue in same transaction
        async with pg_db.transaction() as sess:
            pol = await pol_repo.create({"policy_number": "POL-OB-1", "status": "bound"}, session=sess)
            eid = await outbox.enqueue(
                "policy.bound",
                f"/policies/{pol['id']}",
                {"policy_id": pol["id"]},
                correlation_id="corr-1",
                session=sess,
            )

        bus = _FakeEventBus()
        stats = await outbox.publish_pending(bus)
        assert stats == {"published": 1, "retried": 0, "dead_lettered": 0}
        assert len(bus.published) == 1
        assert bus.published[0]["id"] == eid
        assert bus.published[0]["correlation_id"] == "corr-1"

        # Subsequent poll finds nothing pending
        assert await outbox.publish_pending(bus) == {"published": 0, "retried": 0, "dead_lettered": 0}

        # Failing broker triggers retry -> dead_letter when max_attempts=1
        await outbox.enqueue("claim.filed", "/claims/c1", {"claim_id": "c1"})
        failing_bus = _FakeEventBus(should_fail=True)
        fail_stats = await outbox.publish_pending(failing_bus, max_attempts=1)
        assert fail_stats["dead_lettered"] == 1

    async def test_inbox_deduplication(self, pg_db: PostgresDatabaseAdapter) -> None:
        outbox = OutboxManager(pg_db)
        assert await outbox.mark_inbox_processed("evt-123", "knowledge_sync") is True
        assert await outbox.mark_inbox_processed("evt-123", "knowledge_sync") is False
        # Different consumer can still process the same event
        assert await outbox.mark_inbox_processed("evt-123", "billing_handler") is True


# ---------------------------------------------------------------------------
# Standard OIDC Discovery & Keycloak Role Extraction
# ---------------------------------------------------------------------------


class TestStandardOidcAuth:
    def test_extracts_keycloak_and_entra_roles(self) -> None:
        settings = Settings(oidc_client_id="openinsure-api", oidc_role_claim="roles")
        keycloak_claims = {
            "sub": "u-1",
            "realm_access": {"roles": ["cuo", "senior_underwriter"]},
            "resource_access": {"openinsure-api": {"roles": ["compliance_officer", "cuo"]}},
        }
        roles = extract_roles_from_claims(keycloak_claims, settings)
        assert roles == ["cuo", "senior_underwriter", "compliance_officer"]

        entra_claims = {"sub": "u-2", "roles": ["uw_analyst"]}
        assert extract_roles_from_claims(entra_claims, settings) == ["uw_analyst"]

    def test_resolve_jwks_uri_via_oidc_discovery(self) -> None:
        settings = Settings(
            oidc_discovery_url="http://keycloak:8080/realms/openinsure/.well-known/openid-configuration",
            jwt_issuer="http://keycloak:8080/realms/openinsure",
            jwt_audience="openinsure-api",
        )
        fake_doc = {"jwks_uri": "http://keycloak:8080/realms/openinsure/protocol/openid-connect/certs"}
        with patch("openinsure.rbac.auth._fetch_oidc_discovery", return_value=fake_doc):
            assert _resolve_jwks_uri(settings) == fake_doc["jwks_uri"]


# ---------------------------------------------------------------------------
# MCP Auth & Parameter Forwarding Fixes
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestMcpFixes:
    def test_mcp_auth_headers(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("OPENINSURE_MCP_BEARER_TOKEN", "tok-abc")
        monkeypatch.setenv("OPENINSURE_API_KEY", "key-xyz")
        headers = mcp_server._build_auth_headers(idempotency_key="idem-9")
        assert headers["Authorization"] == "Bearer tok-abc"
        assert headers["X-API-Key"] == "key-xyz"
        assert headers["Idempotency-Key"] == "idem-9"

    async def test_quote_and_bind_forward_parameters(self) -> None:
        with patch.object(mcp_server, "_request", new_callable=AsyncMock, return_value={"ok": True}) as mock_req:
            await mcp_server.quote_submission(
                "sub-1",
                annual_revenue=5_000_000,
                employee_count=120,
                security_score=7.5,
                limit=2_000_000,
                deductible=25_000,
            )
            mock_req.assert_awaited_with(
                "POST",
                "/submissions/sub-1/quote",
                json_body={
                    "annual_revenue": 5_000_000,
                    "employee_count": 120,
                    "security_score": 7.5,
                    "limit": 2_000_000,
                    "deductible": 25_000,
                },
            )

            await mcp_server.bind_submission("sub-1", payment_method="eft")
            mock_req.assert_awaited_with(
                "POST",
                "/submissions/sub-1/bind",
                json_body={"payment_method": "eft"},
                idempotency_key="bind:sub-1",
            )


# ---------------------------------------------------------------------------
# Factory & Deployment Manifests Validation
# ---------------------------------------------------------------------------


class TestSelfhostedDeploymentAndFactory:
    def test_factory_selects_rabbitmq_event_bus(self) -> None:
        clear_factory_caches()
        fake_settings = Settings(
            storage_mode="selfhosted",
            rabbitmq_url="amqp://guest:guest@localhost:5672/",
        )
        with patch("openinsure.infrastructure.factory.get_settings", return_value=fake_settings):
            assert isinstance(get_event_bus(), RabbitMQEventBus)
        clear_factory_caches()

    def test_selfhosted_compose_and_keycloak_realm_valid(self) -> None:
        repo_root = Path(__file__).resolve().parents[2]
        compose = yaml.safe_load((repo_root / "deploy" / "docker-compose.selfhosted.yml").read_text(encoding="utf-8"))
        services = compose["services"]
        for expected in ("postgres", "minio", "rabbitmq", "keycloak", "backend", "outbox-worker", "dashboard"):
            assert expected in services

        realm = json.loads((repo_root / "deploy" / "keycloak" / "realm-openinsure.json").read_text(encoding="utf-8"))
        assert realm["realm"] == "openinsure"
        client_ids = {c["clientId"] for c in realm["clients"]}
        assert {"openinsure-dashboard", "openinsure-api"}.issubset(client_ids)
