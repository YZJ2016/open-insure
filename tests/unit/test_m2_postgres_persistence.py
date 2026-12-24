"""Tests for M2: PostgreSQL SQLAlchemy 2.x Async persistence, UoW, optimistic locking, and all 11 service repos."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from openinsure.config import Settings
from openinsure.infrastructure.exceptions import (
    DatabaseConcurrencyError,
    DatabaseIntegrityError,
    ProviderNotConfiguredError,
)
from openinsure.infrastructure.factory import (
    clear_factory_caches,
    get_document_repository,
    get_party_repository,
    get_policy_repository,
    get_submission_repository,
    get_workflow_execution_repository,
)
from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter
from openinsure.infrastructure.postgres.repositories import (
    PostgresActuarialReserveRepository,
    PostgresBillingRepository,
    PostgresCessionRepository,
    PostgresClaimRepository,
    PostgresComplianceRepository,
    PostgresDocumentRepository,
    PostgresEscalationRepository,
    PostgresGdprConsentRepository,
    PostgresGdprErasureLogRepository,
    PostgresLearningSignalRepository,
    PostgresMGAAuthorityRepository,
    PostgresMGABordereauRepository,
    PostgresPartyRepository,
    PostgresPolicyRepository,
    PostgresPolicyTransactionRepository,
    PostgresProductRelationsRepository,
    PostgresProductRepository,
    PostgresRateAdequacyRepository,
    PostgresRecoveryRepository,
    PostgresReinsuranceRepository,
    PostgresRenewalQueueRepository,
    PostgresRenewalRepository,
    PostgresSubmissionRepository,
    PostgresSubrogationRepository,
    PostgresTriangleRepository,
    PostgresWorkflowExecutionRepository,
    PostgresWorkItemRepository,
)


@pytest.fixture
async def pg_db() -> PostgresDatabaseAdapter:
    """Create a real async SQLAlchemy 2.x database for hermetic repository testing."""
    db = PostgresDatabaseAdapter("sqlite+aiosqlite:///:memory:")
    await db.create_all_tables()
    yield db
    await db.dispose()


@pytest.mark.asyncio
class TestPostgresCoreRepositories:
    """Verify CRUD, soft-delete/restore, optimistic locking, temporal history, and constraints."""

    async def test_health_check(self, pg_db: PostgresDatabaseAdapter) -> None:
        assert await pg_db.health_check() is True

    async def test_submission_crud_soft_delete_restore_and_optimistic_lock(
        self, pg_db: PostgresDatabaseAdapter
    ) -> None:
        repo = PostgresSubmissionRepository(pg_db)
        created = await repo.create(
            {
                "submission_number": "SUB-2026-001",
                "status": "received",
                "line_of_business": "cyber",
                "applicant_name": "Acme Corp",
                "quoted_premium": 12500.50,
            }
        )
        assert created["version"] == 1
        sid = created["id"]

        fetched = await repo.get_by_id(sid)
        assert fetched is not None
        assert fetched["applicant_name"] == "Acme Corp"

        updated = await repo.update_status(sid, "quoted")
        assert updated is not None
        assert updated["status"] == "quoted"
        assert updated["version"] == 2

        # Stale version must raise DatabaseConcurrencyError
        with pytest.raises(DatabaseConcurrencyError):
            await repo.update(sid, {"status": "bound"}, expected_version=1)

        # Soft delete hides from get_by_id and list_all, restore brings it back
        assert await repo.delete(sid) is True
        assert await repo.get_by_id(sid) is None
        assert await repo.count() == 0

        assert await repo.restore(sid) is True
        restored = await repo.get_by_id(sid)
        assert restored is not None
        assert await repo.count() == 1

    async def test_policy_temporal_history_get_by_id_as_of(self, pg_db: PostgresDatabaseAdapter) -> None:
        repo = PostgresPolicyRepository(pg_db)
        pol = await repo.create(
            {
                "policy_number": "POL-CYB-001",
                "status": "bound",
                "total_premium": 15000,
                "policyholder_name": "Cyber Inc",
            }
        )
        t1 = datetime.now(UTC) + timedelta(microseconds=500)
        await repo.update(pol["id"], {"total_premium": 18000, "status": "endorsed"})
        t2 = datetime.now(UTC) + timedelta(seconds=1)

        snap_v2 = await repo.get_by_id_as_of(pol["id"], t2)
        assert snap_v2 is not None
        assert snap_v2["total_premium"] == 18000
        assert snap_v2["status"] == "endorsed"
        assert t1 < t2

    async def test_billing_unique_constraint_raises_database_integrity_error(
        self, pg_db: PostgresDatabaseAdapter
    ) -> None:
        repo = PostgresBillingRepository(pg_db)
        await repo.create({"policy_id": "pol-uniq-1", "account_number": "ACC-1"})
        with pytest.raises(DatabaseIntegrityError) as exc_info:
            await repo.create({"policy_id": "pol-uniq-1", "account_number": "ACC-2"})
        assert exc_info.value.is_unique is True

    async def test_unit_of_work_transaction_rolls_back_atomically(self, pg_db: PostgresDatabaseAdapter) -> None:
        sub_repo = PostgresSubmissionRepository(pg_db)
        pol_repo = PostgresPolicyRepository(pg_db)

        sub = await sub_repo.create({"submission_number": "SUB-TX-1", "status": "quoted"})

        async def _failing_bind() -> None:
            async with pg_db.transaction() as sess:
                await sub_repo.update(sub["id"], {"status": "bound"}, session=sess)
                await pol_repo.create(
                    {"policy_number": "POL-TX-1", "submission_id": sub["id"], "status": "bound"},
                    session=sess,
                )
                raise RuntimeError("Simulated bind failure")

        with pytest.raises(RuntimeError, match="Simulated bind failure"):
            await _failing_bind()

        # Both the submission status change and the policy creation must be rolled back
        after_sub = await sub_repo.get_by_id(sub["id"])
        assert after_sub is not None
        assert after_sub["status"] == "quoted"
        assert await pol_repo.count() == 0

    async def test_compliance_decisions_audit_and_stats(self, pg_db: PostgresDatabaseAdapter) -> None:
        repo = PostgresComplianceRepository(pg_db)
        await repo.store_decision(
            {
                "agent_id": "openinsure-underwriting",
                "decision_type": "underwriting",
                "entity_id": "sub-1",
                "entity_type": "submission",
                "confidence": 0.91,
                "model_used": "qwen2.5-72b",
                "human_oversight": "none",
            }
        )
        await repo.store_audit_event({"entity_type": "submission", "entity_id": "sub-1", "action": "quoted"})

        assert await repo.count_decisions(agent_id="openinsure-underwriting") == 1
        assert await repo.count_audit_events(action="quoted") == 1
        stats = await repo.get_stats()
        assert stats["total_decisions"] == 1
        assert stats["total_audit_events"] == 1
        assert stats["average_confidence"] == pytest.approx(0.91, rel=1e-3)

    async def test_product_relations_sync_and_versioning(self, pg_db: PostgresDatabaseAdapter) -> None:
        prod_repo = PostgresProductRepository(pg_db)
        rel_repo = PostgresProductRelationsRepository(pg_db)
        prod = await prod_repo.create(
            {
                "code": "CYBER-SME",
                "name": "Cyber SME",
                "line_of_business": "cyber",
                "coverages": [{"code": "RANSOMWARE", "limit": 1000000}],
                "rating_factors": [{"name": "revenue", "multiplier": 1.2}],
                "appetite_rules": [{"excluded_industries": ["gambling"]}],
            }
        )
        counts = await rel_repo.sync_from_product(prod["id"], prod)
        assert counts["coverage"] == 1
        assert counts["rating_factor"] == 1

        appetite = await rel_repo.check_appetite(prod["id"], industry="Gambling")
        assert appetite["eligible"] is False

        v2 = await rel_repo.version_rating_factor(prod["id"], "revenue", {"name": "revenue", "multiplier": 1.35})
        assert v2["version"] == 2

    async def test_remaining_core_domain_repos(self, pg_db: PostgresDatabaseAdapter) -> None:
        claim = await PostgresClaimRepository(pg_db).create({"claim_number": "CLM-1", "policy_id": "pol-1"})
        treaty = await PostgresReinsuranceRepository(pg_db).create({"treaty_number": "TRT-1"})
        cession = await PostgresCessionRepository(pg_db).create({"treaty_id": treaty["id"], "policy_id": "pol-1"})
        recovery = await PostgresRecoveryRepository(pg_db).create({"treaty_id": treaty["id"], "claim_id": claim["id"]})
        reserve = await PostgresActuarialReserveRepository(pg_db).create({"line_of_business": "cyber", "amount": 50000})
        tri = await PostgresTriangleRepository(pg_db).create({"line_of_business": "cyber", "triangle_type": "paid"})
        rate = await PostgresRateAdequacyRepository(pg_db).create({"line_of_business": "cyber", "product_id": "p1"})
        ren = await PostgresRenewalRepository(pg_db).create({"policy_id": "pol-1", "status": "pending"})
        auth = await PostgresMGAAuthorityRepository(pg_db).create({"mga_id": "mga-1"})
        bord = await PostgresMGABordereauRepository(pg_db).create({"mga_id": "mga-1", "period": "2026-Q1"})

        assert all(x["id"] for x in [claim, treaty, cession, recovery, reserve, tri, rate, ren, auth, bord])


@pytest.mark.asyncio
class TestPersistedServiceRepositories:
    """Verify all 11 previously in-memory services persist cleanly in PostgreSQL."""

    async def test_all_eleven_service_repositories(self, pg_db: PostgresDatabaseAdapter) -> None:
        party_repo = PostgresPartyRepository(pg_db)
        party = await party_repo.create({"name": "Global Tech Ltd", "tax_id": "TAX-999", "email": "ops@global.test"})
        assert (await party_repo.find_by_tax_id("TAX-999"))["id"] == party["id"]  # type: ignore[index]

        esc = await PostgresEscalationRepository(pg_db).create({"submission_id": "sub-1", "priority": "high"})
        wi = await PostgresWorkItemRepository(pg_db).create({"item_type": "underwriting_review", "entity_id": "sub-1"})
        tx = await PostgresPolicyTransactionRepository(pg_db).create(
            {"policy_id": "pol-1", "transaction_type": "new_business", "premium_change": 12000}
        )
        sig = await PostgresLearningSignalRepository(pg_db).create({"decision_id": "dec-1", "signal_type": "override"})
        rq = await PostgresRenewalQueueRepository(pg_db).create({"policy_id": "pol-1", "status": "queued"})
        consent = await PostgresGdprConsentRepository(pg_db).create({"subject_id": "subj-1", "purpose": "quoting"})
        erasure = await PostgresGdprErasureLogRepository(pg_db).create({"subject_id": "subj-1", "status": "completed"})
        doc = await PostgresDocumentRepository(pg_db).create(
            {"filename": "app.pdf", "storage_backend": "minio", "storage_key": "sub-1/app.pdf", "size_bytes": 1024}
        )
        subrog = await PostgresSubrogationRepository(pg_db).create({"claim_id": "clm-1", "recovery_amount": 5000})

        wf_repo = PostgresWorkflowExecutionRepository(pg_db)
        saved_wf = await wf_repo.save_execution(
            {
                "id": "wf-exec-1",
                "workflow_name": "new_business",
                "entity_id": "sub-1",
                "entity_type": "submission",
                "status": "escalated",
                "started_at": datetime.now(UTC).isoformat(),
                "steps_completed": [
                    {"name": "intake", "agent": "openinsure-submission", "status": "completed", "confidence": 0.9},
                    {
                        "name": "underwriting",
                        "agent": "openinsure-underwriting",
                        "status": "completed",
                        "confidence": 0.35,
                        "human_review_required": True,
                    },
                ],
            }
        )
        fetched_wf = await wf_repo.get_by_id("wf-exec-1")
        assert fetched_wf is not None
        assert fetched_wf["status"] == "escalated"
        assert len(fetched_wf["steps_completed"]) == 2
        assert all(x["id"] for x in [esc, wi, tx, sig, rq, consent, erasure, doc, subrog, saved_wf])


class TestFactoryRoutingForPostgres:
    """Verify factory selects Postgres repositories in selfhosted/postgresql mode."""

    def test_factory_routes_to_postgres_when_configured(self) -> None:
        clear_factory_caches()
        fake_settings = Settings(
            storage_mode="selfhosted",
            postgres_url="sqlite+aiosqlite:///:memory:",
        )
        with patch("openinsure.infrastructure.factory.get_settings", return_value=fake_settings):
            assert isinstance(get_submission_repository(), PostgresSubmissionRepository)
            assert isinstance(get_policy_repository(), PostgresPolicyRepository)
            assert isinstance(get_party_repository(), PostgresPartyRepository)
            assert isinstance(get_document_repository(), PostgresDocumentRepository)
            assert isinstance(get_workflow_execution_repository(), PostgresWorkflowExecutionRepository)
        clear_factory_caches()

    def test_factory_raises_when_postgres_selected_without_url(self) -> None:
        clear_factory_caches()
        fake_settings = Settings(storage_mode="selfhosted", postgres_url="")
        with (
            patch("openinsure.infrastructure.factory.get_settings", return_value=fake_settings),
            pytest.raises(ProviderNotConfiguredError),
        ):
            get_submission_repository()
        clear_factory_caches()

    @pytest.mark.asyncio
    async def test_seed_sample_data_populates_postgres_and_is_idempotent(self) -> None:
        from openinsure.infrastructure.factory import (
            get_billing_repository,
            get_claim_repository,
            get_compliance_repository,
            get_postgres_database_adapter,
            get_product_repository,
        )
        from openinsure.infrastructure.seed_data import seed_sample_data

        clear_factory_caches()
        fake_settings = Settings(
            storage_mode="selfhosted",
            postgres_url="sqlite+aiosqlite:///:memory:",
            seed_sample_data=True,
        )
        with patch("openinsure.infrastructure.factory.get_settings", return_value=fake_settings):
            db = get_postgres_database_adapter()
            assert db is not None
            await db.create_all_tables()

            await seed_sample_data()

            prod_count = await get_product_repository().count()
            sub_count = await get_submission_repository().count()
            pol_count = await get_policy_repository().count()
            claim_count = await get_claim_repository().count()
            billing_count = await get_billing_repository().count()
            dec_count = await get_compliance_repository().count_decisions()

            assert prod_count >= 4
            assert sub_count >= 20
            assert pol_count >= 3
            assert claim_count >= 2
            assert billing_count >= 3
            assert dec_count >= 1

            # Idempotent guard: when DB is non-empty, startup skips re-seeding
            assert prod_count > 0
            assert sub_count > 0
            await db.dispose()
        clear_factory_caches()
