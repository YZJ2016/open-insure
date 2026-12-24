"""Application configuration using pydantic-settings.

Supports both Azure and self-hosted (non-Azure) deployments via independent
per-component provider selectors while maintaining full backward compatibility
with ``OPENINSURE_STORAGE_MODE`` (``memory`` | ``azure`` | ``selfhosted``).
"""

from __future__ import annotations

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VALID_STORAGE_MODES = {"memory", "azure", "selfhosted"}
VALID_DATABASE_PROVIDERS = {"", "memory", "azure_sql", "postgresql"}
VALID_AGENT_RUNTIMES = {"", "foundry", "local"}
VALID_LLM_PROVIDERS = {"", "foundry", "openai_compatible", "none"}
VALID_KNOWLEDGE_PROVIDERS = {"", "memory", "azure", "pgvector"}
VALID_STORAGE_PROVIDERS = {"", "memory", "azure_blob", "minio", "local_fs"}
VALID_OCR_PROVIDERS = {"", "local_text", "azure_di", "http", "vlm"}
VALID_EVENT_BUS_PROVIDERS = {"", "memory", "azure", "rabbitmq"}
VALID_AUTH_PROVIDERS = {"", "dev", "api_key", "oidc", "entra"}
VALID_OBSERVABILITY_PROVIDERS = {"", "none", "otlp", "azure_monitor"}


def _validate_choice(value: str, allowed: set[str], field_name: str) -> str:
    normalized = value.strip().lower()
    if normalized not in allowed:
        valid_str = ", ".join(sorted(v for v in allowed if v))
        msg = f"Invalid {field_name} '{value}'. Must be one of: {valid_str}"
        raise ValueError(msg)
    return normalized


class Settings(BaseSettings):
    """OpenInsure application settings.

    All settings loaded from environment variables with OPENINSURE_ prefix.
    """

    model_config = SettingsConfigDict(
        env_prefix="OPENINSURE_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "OpenInsure"
    app_version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"
    auto_migrate: bool = True
    seed_sample_data: bool = False

    # ------------------------------------------------------------------
    # Provider selectors (empty string = derive from storage_mode)
    # ------------------------------------------------------------------
    storage_mode: str = "memory"  # "memory", "azure", or "selfhosted"
    database_provider: str = ""  # "memory" | "azure_sql" | "postgresql"
    agent_runtime: str = ""  # "foundry" | "local"
    llm_provider: str = ""  # "foundry" | "openai_compatible" | "none"
    knowledge_provider: str = ""  # "memory" | "azure" | "pgvector"
    storage_provider: str = ""  # "memory" | "azure_blob" | "minio" | "local_fs"
    ocr_provider: str = ""  # "local_text" | "azure_di" | "http" | "vlm"
    event_bus_provider: str = ""  # "memory" | "azure" | "rabbitmq"
    auth_provider: str = ""  # "dev" | "api_key" | "oidc" | "entra"
    observability_provider: str = ""  # "none" | "otlp" | "azure_monitor"
    strict_provider_validation: bool = False

    # ------------------------------------------------------------------
    # PostgreSQL (non-Azure relational + pgvector database)
    # ------------------------------------------------------------------
    postgres_url: str = ""  # SENSITIVE — e.g. postgresql+asyncpg://user:pass@host:5432/openinsure
    postgres_pool_size: int = 10
    postgres_max_overflow: int = 20
    postgres_echo: bool = False

    # ------------------------------------------------------------------
    # Generic OpenAI-Compatible LLM & Embedding (vLLM / Ollama / OpenAI / DeepSeek / Qwen)
    # ------------------------------------------------------------------
    llm_base_url: str = ""  # e.g. http://vllm:8000/v1
    llm_api_key: str = ""  # SENSITIVE
    llm_model: str = ""
    llm_timeout_seconds: float = 60.0

    embedding_provider: str = ""  # "openai_compatible" | "azure" | "none"
    embedding_base_url: str = ""
    embedding_api_key: str = ""  # SENSITIVE
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536

    # ------------------------------------------------------------------
    # Non-Azure Object Storage (MinIO / S3 / Local FS)
    # ------------------------------------------------------------------
    s3_endpoint_url: str = ""  # e.g. http://minio:9000
    s3_access_key: str = ""  # SENSITIVE
    s3_secret_key: str = ""  # SENSITIVE
    s3_bucket_name: str = "openinsure-documents"
    s3_region: str = "us-east-1"
    local_storage_path: str = "./data/documents"

    # ------------------------------------------------------------------
    # Non-Azure OCR (HTTP PaddleOCR/MinerU or VLM)
    # ------------------------------------------------------------------
    ocr_endpoint_url: str = ""
    ocr_api_key: str = ""  # SENSITIVE
    ocr_vlm_model: str = ""

    # ------------------------------------------------------------------
    # RabbitMQ (non-Azure event bus)
    # ------------------------------------------------------------------
    rabbitmq_url: str = ""  # SENSITIVE — e.g. amqp://guest:guest@rabbitmq:5672/
    rabbitmq_exchange: str = "openinsure.events"
    rabbitmq_queue: str = "openinsure.events.queue"

    # ------------------------------------------------------------------
    # Standard OIDC (Keycloak / Authing / Auth0 / Entra ID)
    # ------------------------------------------------------------------
    oidc_discovery_url: str = ""
    oidc_client_id: str = ""
    oidc_role_claim: str = "roles"

    # ------------------------------------------------------------------
    # OpenTelemetry OTLP Observability
    # ------------------------------------------------------------------
    otel_exporter_otlp_endpoint: str = ""
    otel_service_name: str = "openinsure-api"

    # ------------------------------------------------------------------
    # Azure SQL Database (optional Azure provider)
    # ------------------------------------------------------------------
    sql_connection_string: str = ""  # SENSITIVE — use Container App secrets (secretRef) in production
    sql_database_name: str = "openinsure"

    # Azure Cosmos DB (NoSQL API)
    cosmos_endpoint: str = ""
    cosmos_database_name: str = "openinsure-knowledge"
    cosmos_graph_name: str = "insurance-graph"
    cosmos_key: str = ""  # SENSITIVE — use Container App secrets (secretRef) in production

    # Azure AI Search
    search_endpoint: str = ""
    search_index_name: str = "openinsure-knowledge"
    search_connection_id: str = ""  # Foundry project connection ID for AI Search
    search_admin_key: str = ""  # SENSITIVE — use Container App secrets (secretRef) in production

    # Azure Blob Storage
    storage_account_url: str = ""
    storage_container_name: str = "documents"

    # Azure Event Grid / Service Bus
    eventgrid_endpoint: str = ""
    servicebus_connection_string: str = ""  # SENSITIVE — use Container App secrets (secretRef) in production
    servicebus_queue_name: str = "openinsure-events"

    # Azure AI / Foundry
    foundry_project_endpoint: str = ""
    foundry_model_deployment: str = "gpt-5.2"

    # Azure AI Document Intelligence
    document_intelligence_endpoint: str = ""

    # CORS
    cors_origins: str = ""

    # Authentication
    api_key: str = ""  # SENSITIVE — use Container App secrets (secretRef) in production
    require_auth: bool = False
    # "production" = full JWKS validation; set to "dev" explicitly for local dev only
    jwt_validation_mode: str = "production"
    jwt_issuer: str = ""  # Expected issuer (iss) claim, e.g. https://login.microsoftonline.com/{tenant}/v2.0
    jwt_audience: str = ""  # Expected audience (aud) claim, e.g. api://<client-id>

    # Rate limiting
    rate_limit_per_minute: int = 100
    rate_limit_auth_per_minute: int = 10
    rate_limit_foundry_per_minute: int = 20

    # Deployment
    deployment_type: str = "mga"  # "carrier" or "mga"

    # Server
    host: str = "0.0.0.0"  # nosec B104 — bind-all is intentional for container deployment
    port: int = 8000
    workers: int = 4

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------
    @field_validator("storage_mode")
    @classmethod
    def _check_storage_mode(cls, v: str) -> str:
        return _validate_choice(v, VALID_STORAGE_MODES, "storage_mode")

    @field_validator("database_provider")
    @classmethod
    def _check_database_provider(cls, v: str) -> str:
        return _validate_choice(v, VALID_DATABASE_PROVIDERS, "database_provider")

    @field_validator("agent_runtime")
    @classmethod
    def _check_agent_runtime(cls, v: str) -> str:
        return _validate_choice(v, VALID_AGENT_RUNTIMES, "agent_runtime")

    @field_validator("llm_provider")
    @classmethod
    def _check_llm_provider(cls, v: str) -> str:
        return _validate_choice(v, VALID_LLM_PROVIDERS, "llm_provider")

    @field_validator("knowledge_provider")
    @classmethod
    def _check_knowledge_provider(cls, v: str) -> str:
        return _validate_choice(v, VALID_KNOWLEDGE_PROVIDERS, "knowledge_provider")

    @field_validator("storage_provider")
    @classmethod
    def _check_storage_provider(cls, v: str) -> str:
        return _validate_choice(v, VALID_STORAGE_PROVIDERS, "storage_provider")

    @field_validator("ocr_provider")
    @classmethod
    def _check_ocr_provider(cls, v: str) -> str:
        return _validate_choice(v, VALID_OCR_PROVIDERS, "ocr_provider")

    @field_validator("event_bus_provider")
    @classmethod
    def _check_event_bus_provider(cls, v: str) -> str:
        return _validate_choice(v, VALID_EVENT_BUS_PROVIDERS, "event_bus_provider")

    @field_validator("auth_provider")
    @classmethod
    def _check_auth_provider(cls, v: str) -> str:
        return _validate_choice(v, VALID_AUTH_PROVIDERS, "auth_provider")

    @field_validator("observability_provider")
    @classmethod
    def _check_observability_provider(cls, v: str) -> str:
        return _validate_choice(v, VALID_OBSERVABILITY_PROVIDERS, "observability_provider")

    # ------------------------------------------------------------------
    # Resolved provider properties (component override -> storage_mode default)
    # ------------------------------------------------------------------
    @property
    def resolved_database_provider(self) -> str:
        if self.database_provider:
            return self.database_provider
        if self.storage_mode == "azure":
            return "azure_sql"
        if self.storage_mode == "selfhosted":
            return "postgresql"
        return "memory"

    @property
    def resolved_agent_runtime(self) -> str:
        if self.agent_runtime:
            return self.agent_runtime
        if self.storage_mode == "selfhosted" or (self.llm_base_url and not self.foundry_project_endpoint):
            return "local"
        return "foundry"

    @property
    def resolved_llm_provider(self) -> str:
        if self.llm_provider:
            return self.llm_provider
        if self.storage_mode == "selfhosted" or (self.llm_base_url and not self.foundry_project_endpoint):
            return "openai_compatible"
        if self.foundry_project_endpoint or self.storage_mode == "azure":
            return "foundry"
        return "none"

    @property
    def resolved_knowledge_provider(self) -> str:
        if self.knowledge_provider:
            return self.knowledge_provider
        if self.storage_mode == "azure":
            return "azure"
        if self.storage_mode == "selfhosted":
            return "pgvector"
        return "memory"

    @property
    def resolved_storage_provider(self) -> str:
        if self.storage_provider:
            return self.storage_provider
        if self.storage_mode == "azure":
            return "azure_blob"
        if self.storage_mode == "selfhosted":
            return "minio" if self.s3_endpoint_url else "local_fs"
        return "memory"

    @property
    def resolved_ocr_provider(self) -> str:
        if self.ocr_provider:
            return self.ocr_provider
        if self.document_intelligence_endpoint:
            return "azure_di"
        if self.ocr_endpoint_url:
            return "http"
        if self.ocr_vlm_model:
            return "vlm"
        return "local_text"

    @property
    def resolved_event_bus_provider(self) -> str:
        if self.event_bus_provider:
            return self.event_bus_provider
        if self.storage_mode == "azure":
            return "azure"
        if self.storage_mode == "selfhosted":
            return "rabbitmq" if self.rabbitmq_url else "memory"
        return "memory"

    @property
    def resolved_auth_provider(self) -> str:
        if self.auth_provider:
            return self.auth_provider
        if self.oidc_discovery_url:
            return "oidc"
        if self.jwt_issuer:
            return "entra" if "microsoftonline.com" in self.jwt_issuer else "oidc"
        if self.api_key:
            return "api_key"
        return "dev"

    @property
    def resolved_observability_provider(self) -> str:
        if self.observability_provider:
            return self.observability_provider
        if self.otel_exporter_otlp_endpoint:
            return "otlp"
        return "none"

    def validate_provider_requirements(self) -> None:
        """Fail fast when a persistent provider is selected without required config.

        Only enforced when ``strict_provider_validation`` is True or when
        running in non-debug ``selfhosted`` mode with explicit providers.
        """
        strict = self.strict_provider_validation or (not self.debug and self.storage_mode == "selfhosted")
        if not strict:
            return

        errors: list[str] = []
        if self.resolved_database_provider == "postgresql" and not self.postgres_url:
            errors.append("OPENINSURE_POSTGRES_URL is required when database_provider='postgresql'")
        if self.resolved_database_provider == "azure_sql" and not self.sql_connection_string:
            errors.append("OPENINSURE_SQL_CONNECTION_STRING is required when database_provider='azure_sql'")
        if self.resolved_storage_provider == "minio" and not self.s3_endpoint_url:
            errors.append("OPENINSURE_S3_ENDPOINT_URL is required when storage_provider='minio'")
        if self.resolved_event_bus_provider == "rabbitmq" and not self.rabbitmq_url:
            errors.append("OPENINSURE_RABBITMQ_URL is required when event_bus_provider='rabbitmq'")
        if self.resolved_llm_provider == "openai_compatible" and not self.llm_base_url:
            errors.append("OPENINSURE_LLM_BASE_URL is required when llm_provider='openai_compatible'")

        if errors:
            raise ValueError("; ".join(errors))


def get_settings() -> Settings:
    """Get application settings singleton."""
    return Settings()
