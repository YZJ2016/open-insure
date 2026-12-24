"""Service factory — instantiates memory, Azure, or self-hosted (PostgreSQL/non-Azure) adapters.

Provider selection uses ``settings.resolved_*_provider`` properties, which honor
explicit per-component overrides and fall back to ``OPENINSURE_STORAGE_MODE``
(``memory`` | ``azure`` | ``selfhosted``).
"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING, Any

from openinsure.config import get_settings
from openinsure.infrastructure.exceptions import ProviderNotConfiguredError

if TYPE_CHECKING:
    from openinsure.infrastructure.database import DatabaseAdapter
    from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter
    from openinsure.infrastructure.repository import BaseRepository


# ---------------------------------------------------------------------------
# Database adapters
# ---------------------------------------------------------------------------


@lru_cache
def get_database_adapter() -> DatabaseAdapter | None:
    """Return a shared Azure SQL DatabaseAdapter, or ``None`` when not configured."""
    settings = get_settings()
    if not settings.sql_connection_string:
        return None
    from openinsure.infrastructure.database import DatabaseAdapter

    return DatabaseAdapter(settings.sql_connection_string, settings.sql_database_name)


@lru_cache
def get_postgres_database_adapter() -> PostgresDatabaseAdapter | None:
    """Return a shared PostgresDatabaseAdapter when PostgreSQL is active."""
    settings = get_settings()
    if settings.resolved_database_provider != "postgresql":
        return None
    if not settings.postgres_url:
        raise ProviderNotConfiguredError("OPENINSURE_POSTGRES_URL is required when database_provider='postgresql'")
    from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter

    return PostgresDatabaseAdapter(
        settings.postgres_url,
        pool_size=settings.postgres_pool_size,
        max_overflow=settings.postgres_max_overflow,
        echo=settings.postgres_echo,
    )


def _require_pg() -> PostgresDatabaseAdapter:
    db = get_postgres_database_adapter()
    if db is None:
        raise ProviderNotConfiguredError("PostgreSQL database adapter is not configured")
    return db


# ---------------------------------------------------------------------------
# Core domain repositories (memory | azure_sql | postgresql)
# ---------------------------------------------------------------------------


@lru_cache
def get_submission_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresSubmissionRepository

        return PostgresSubmissionRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_submissions import SqlSubmissionRepository

        return SqlSubmissionRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.submissions import InMemorySubmissionRepository

    return InMemorySubmissionRepository()


@lru_cache
def get_policy_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresPolicyRepository

        return PostgresPolicyRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_policies import SqlPolicyRepository

        return SqlPolicyRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.policies import InMemoryPolicyRepository

    return InMemoryPolicyRepository()


@lru_cache
def get_claim_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresClaimRepository

        return PostgresClaimRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_claims import SqlClaimRepository

        return SqlClaimRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.claims import InMemoryClaimRepository

    return InMemoryClaimRepository()


@lru_cache
def get_product_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresProductRepository

        return PostgresProductRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_products import SqlProductRepository

        return SqlProductRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.products import InMemoryProductRepository

    return InMemoryProductRepository()


@lru_cache
def get_billing_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresBillingRepository

        return PostgresBillingRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_billing import SqlBillingRepository

        return SqlBillingRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.billing import InMemoryBillingRepository

    return InMemoryBillingRepository()


# -- actuarial repositories -------------------------------------------------


@lru_cache
def get_actuarial_reserve_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresActuarialReserveRepository

        return PostgresActuarialReserveRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_actuarial import SqlActuarialReserveRepository

        return SqlActuarialReserveRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.actuarial import InMemoryActuarialReserveRepository

    return InMemoryActuarialReserveRepository()


@lru_cache
def get_triangle_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresTriangleRepository

        return PostgresTriangleRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_actuarial import SqlTriangleRepository

        return SqlTriangleRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.actuarial import InMemoryTriangleRepository

    return InMemoryTriangleRepository()


@lru_cache
def get_rate_adequacy_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresRateAdequacyRepository

        return PostgresRateAdequacyRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_actuarial import SqlRateAdequacyRepository

        return SqlRateAdequacyRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.actuarial import InMemoryRateAdequacyRepository

    return InMemoryRateAdequacyRepository()


@lru_cache
def get_compliance_repository() -> Any:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.compliance import PostgresComplianceRepository

        return PostgresComplianceRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_compliance import SqlComplianceRepository

        return SqlComplianceRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.compliance import InMemoryComplianceRepository

    return InMemoryComplianceRepository()


@lru_cache
def get_reinsurance_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresReinsuranceRepository

        return PostgresReinsuranceRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_reinsurance import SqlReinsuranceRepository

        return SqlReinsuranceRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.reinsurance import InMemoryReinsuranceRepository

    return InMemoryReinsuranceRepository()


@lru_cache
def get_cession_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresCessionRepository

        return PostgresCessionRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_reinsurance import SqlCessionRepository

        return SqlCessionRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.reinsurance_sub import InMemoryCessionRepository

    return InMemoryCessionRepository()


@lru_cache
def get_recovery_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresRecoveryRepository

        return PostgresRecoveryRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_reinsurance import SqlRecoveryRepository

        return SqlRecoveryRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.reinsurance_sub import InMemoryRecoveryRepository

    return InMemoryRecoveryRepository()


@lru_cache
def get_renewal_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresRenewalRepository

        return PostgresRenewalRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_renewals import SqlRenewalRepository

        return SqlRenewalRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.renewals import InMemoryRenewalRepository

    return InMemoryRenewalRepository()


@lru_cache
def get_mga_authority_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresMGAAuthorityRepository

        return PostgresMGAAuthorityRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_mga import SqlMGAAuthorityRepository

        return SqlMGAAuthorityRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.mga import InMemoryMGAAuthorityRepository

    return InMemoryMGAAuthorityRepository()


@lru_cache
def get_mga_bordereau_repository() -> BaseRepository:
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.core import PostgresMGABordereauRepository

        return PostgresMGABordereauRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_mga import SqlMGABordereauRepository

        return SqlMGABordereauRepository(get_database_adapter())  # type: ignore[arg-type]
    from openinsure.infrastructure.repositories.mga import InMemoryMGABordereauRepository

    return InMemoryMGABordereauRepository()


@lru_cache
def get_product_relations_repository() -> Any:
    """Return a ProductRelationsRepository when PostgreSQL or Azure SQL is configured."""
    settings = get_settings()
    provider = settings.resolved_database_provider
    if provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.product_relations import (
            PostgresProductRelationsRepository,
        )

        return PostgresProductRelationsRepository(_require_pg())
    if provider == "azure_sql" and settings.sql_connection_string:
        from openinsure.infrastructure.repositories.sql_product_relations import ProductRelationsRepository

        return ProductRelationsRepository(get_database_adapter())  # type: ignore[arg-type]
    return None


# ---------------------------------------------------------------------------
# Newly persisted repositories for the 11 previously in-memory services
# ---------------------------------------------------------------------------


@lru_cache
def get_party_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresPartyRepository

        return PostgresPartyRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryPartyRepository

    return InMemoryPartyRepository()


@lru_cache
def get_escalation_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresEscalationRepository

        return PostgresEscalationRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryEscalationRepository

    return InMemoryEscalationRepository()


@lru_cache
def get_work_item_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresWorkItemRepository

        return PostgresWorkItemRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryWorkItemRepository

    return InMemoryWorkItemRepository()


@lru_cache
def get_policy_transaction_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresPolicyTransactionRepository

        return PostgresPolicyTransactionRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryPolicyTransactionRepository

    return InMemoryPolicyTransactionRepository()


@lru_cache
def get_learning_signal_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresLearningSignalRepository

        return PostgresLearningSignalRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryLearningSignalRepository

    return InMemoryLearningSignalRepository()


@lru_cache
def get_renewal_queue_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresRenewalQueueRepository

        return PostgresRenewalQueueRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryRenewalQueueRepository

    return InMemoryRenewalQueueRepository()


@lru_cache
def get_gdpr_consent_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresGdprConsentRepository

        return PostgresGdprConsentRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryGdprConsentRepository

    return InMemoryGdprConsentRepository()


@lru_cache
def get_gdpr_erasure_log_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresGdprErasureLogRepository

        return PostgresGdprErasureLogRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryGdprErasureLogRepository

    return InMemoryGdprErasureLogRepository()


@lru_cache
def get_workflow_execution_repository() -> Any:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresWorkflowExecutionRepository

        return PostgresWorkflowExecutionRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryWorkflowExecutionRepository

    return InMemoryWorkflowExecutionRepository()


@lru_cache
def get_document_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresDocumentRepository

        return PostgresDocumentRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemoryDocumentRepository

    return InMemoryDocumentRepository()


@lru_cache
def get_subrogation_repository() -> BaseRepository:
    if get_settings().resolved_database_provider == "postgresql":
        from openinsure.infrastructure.postgres.repositories.services import PostgresSubrogationRepository

        return PostgresSubrogationRepository(_require_pg())
    from openinsure.infrastructure.repositories.in_memory_services import InMemorySubrogationRepository

    return InMemorySubrogationRepository()


# ---------------------------------------------------------------------------
# Non-DB infrastructure adapters (EventBus, Storage, Knowledge, Search, OCR)
# ---------------------------------------------------------------------------


@lru_cache
def get_event_bus() -> Any:
    """Return a shared EventBus adapter (RabbitMQ or Azure), or ``None`` when not configured."""
    settings = get_settings()
    provider = settings.resolved_event_bus_provider
    if provider == "rabbitmq" and settings.rabbitmq_url:
        from openinsure.infrastructure.messaging.rabbitmq import RabbitMQEventBus

        return RabbitMQEventBus(
            settings.rabbitmq_url,
            exchange_name=settings.rabbitmq_exchange,
            default_queue_name=settings.rabbitmq_queue,
        )
    if provider == "azure" and settings.eventgrid_endpoint:
        from openinsure.infrastructure.event_bus import EventBusAdapter

        return EventBusAdapter(
            event_grid_endpoint=settings.eventgrid_endpoint,
            service_bus_namespace=settings.servicebus_connection_string,
        )
    return None


@lru_cache
def get_blob_storage() -> Any:
    """Return a shared BlobStorageAdapter, or ``None`` when not configured."""
    settings = get_settings()
    if settings.resolved_storage_provider == "azure_blob" and settings.storage_account_url:
        from openinsure.infrastructure.blob_storage import BlobStorageAdapter

        return BlobStorageAdapter(settings.storage_account_url, settings.storage_container_name)
    return None


@lru_cache
def get_embedding_provider() -> Any:
    """Return an EmbeddingProvider for pgvector RAG indexing and query embedding."""
    settings = get_settings()
    base_url = settings.embedding_base_url or settings.llm_base_url
    if base_url and settings.embedding_provider != "none":
        from openinsure.infrastructure.retrieval.embeddings import OpenAICompatibleEmbeddingProvider

        return OpenAICompatibleEmbeddingProvider(
            base_url=base_url,
            model=settings.embedding_model,
            api_key=settings.embedding_api_key or settings.llm_api_key,
        )
    from openinsure.infrastructure.retrieval.embeddings import DeterministicLocalEmbeddingProvider

    return DeterministicLocalEmbeddingProvider()


@lru_cache
def get_pgvector_knowledge_store() -> Any:
    """Return a PgVectorKnowledgeStore when ``knowledge_provider='pgvector'``."""
    settings = get_settings()
    if settings.resolved_knowledge_provider != "pgvector":
        return None
    from openinsure.infrastructure.retrieval.pgvector_store import PgVectorKnowledgeStore

    return PgVectorKnowledgeStore(_require_pg(), embedding_provider=get_embedding_provider())


@lru_cache
def get_object_storage() -> Any:
    """Return the configured ObjectStorage adapter (MinIO/S3, LocalFS, or Azure Blob)."""
    settings = get_settings()
    provider = settings.resolved_storage_provider
    if provider == "minio":
        from openinsure.infrastructure.storage.s3_minio import MinioS3StorageAdapter

        return MinioS3StorageAdapter(
            endpoint_url=settings.s3_endpoint_url,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            bucket_name=settings.s3_bucket_name,
            region=settings.s3_region,
        )
    if provider == "local_fs":
        from openinsure.infrastructure.storage.local_fs import LocalFsStorageAdapter

        return LocalFsStorageAdapter(settings.local_storage_path)
    if provider == "azure_blob":
        return get_blob_storage()
    return None


@lru_cache
def get_ocr_provider() -> Any:
    """Return the configured OcrProvider (HTTP PaddleOCR/MinerU, VLM, LocalText, or Azure DI)."""
    settings = get_settings()
    provider = settings.resolved_ocr_provider
    if provider == "http" and settings.ocr_endpoint_url:
        from openinsure.infrastructure.ocr.providers import HttpOcrProvider

        return HttpOcrProvider(endpoint_url=settings.ocr_endpoint_url, api_key=settings.ocr_api_key)
    if provider == "vlm" and settings.llm_base_url and (settings.ocr_vlm_model or settings.llm_model):
        from openinsure.infrastructure.ocr.providers import VlmOcrProvider

        return VlmOcrProvider(
            base_url=settings.llm_base_url,
            model=settings.ocr_vlm_model or settings.llm_model,
            api_key=settings.llm_api_key,
        )
    if provider == "azure_di" and settings.document_intelligence_endpoint:
        return get_document_intelligence()
    from openinsure.infrastructure.ocr.providers import LocalTextOcrProvider

    return LocalTextOcrProvider()


@lru_cache
def get_knowledge_store() -> Any:
    """Return PgVectorKnowledgeStore or CosmosKnowledgeStore when configured, else ``None``."""
    settings = get_settings()
    if settings.resolved_knowledge_provider == "pgvector":
        return get_pgvector_knowledge_store()
    if settings.resolved_knowledge_provider == "azure" and settings.cosmos_endpoint:
        from openinsure.infrastructure.cosmos_nosql import CosmosKnowledgeStore

        return CosmosKnowledgeStore(
            settings.cosmos_endpoint,
            settings.cosmos_database_name,
            settings.cosmos_graph_name,
            cosmos_key=settings.cosmos_key,
        )
    return None


@lru_cache
def get_in_memory_knowledge_store() -> Any:
    """Return the always-available in-memory knowledge store."""
    from openinsure.infrastructure.knowledge_store import get_knowledge_store as _get_mem

    return _get_mem()


@lru_cache
def get_search_adapter() -> Any:
    """Return PgVectorKnowledgeStore or Azure SearchAdapter when configured, else ``None``."""
    settings = get_settings()
    if settings.resolved_knowledge_provider == "pgvector":
        return get_pgvector_knowledge_store()
    if settings.resolved_knowledge_provider == "azure" and settings.search_endpoint:
        from openinsure.infrastructure.ai_search import SearchAdapter

        return SearchAdapter(settings.search_endpoint, settings.search_index_name)
    return None


@lru_cache
def get_document_intelligence() -> Any:
    """Return a DocumentIntelligenceAdapter, or ``None`` when not configured."""
    settings = get_settings()
    if settings.resolved_ocr_provider == "azure_di" and settings.document_intelligence_endpoint:
        from openinsure.infrastructure.document_intelligence import DocumentIntelligenceAdapter

        return DocumentIntelligenceAdapter(settings.document_intelligence_endpoint)
    return None


@lru_cache
def get_audit_service() -> Any:
    """Return a shared AuditService instance."""
    from openinsure.services.audit_service import AuditService

    db = get_database_adapter()
    return AuditService(db)


_ALL_CACHED_FACTORIES = (
    get_database_adapter,
    get_postgres_database_adapter,
    get_submission_repository,
    get_policy_repository,
    get_claim_repository,
    get_product_repository,
    get_billing_repository,
    get_actuarial_reserve_repository,
    get_triangle_repository,
    get_rate_adequacy_repository,
    get_compliance_repository,
    get_reinsurance_repository,
    get_cession_repository,
    get_recovery_repository,
    get_renewal_repository,
    get_mga_authority_repository,
    get_mga_bordereau_repository,
    get_product_relations_repository,
    get_party_repository,
    get_escalation_repository,
    get_work_item_repository,
    get_policy_transaction_repository,
    get_learning_signal_repository,
    get_renewal_queue_repository,
    get_gdpr_consent_repository,
    get_gdpr_erasure_log_repository,
    get_workflow_execution_repository,
    get_document_repository,
    get_subrogation_repository,
    get_event_bus,
    get_blob_storage,
    get_embedding_provider,
    get_pgvector_knowledge_store,
    get_object_storage,
    get_ocr_provider,
    get_knowledge_store,
    get_in_memory_knowledge_store,
    get_search_adapter,
    get_document_intelligence,
    get_audit_service,
)


def clear_factory_caches() -> None:
    """Clear all cached adapter/repository singletons (used in tests & reconfig)."""
    for fn in _ALL_CACHED_FACTORIES:
        fn.cache_clear()
