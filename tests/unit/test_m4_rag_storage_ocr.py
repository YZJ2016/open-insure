"""Tests for M4: pgvector hybrid RAG, MinIO/LocalFS object storage, and pluggable OCR providers."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import httpx
import pytest

from openinsure.config import Settings
from openinsure.infrastructure.factory import (
    clear_factory_caches,
    get_object_storage,
    get_ocr_provider,
    get_search_adapter,
)
from openinsure.infrastructure.ocr import HttpOcrProvider, LocalTextOcrProvider, VlmOcrProvider
from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter
from openinsure.infrastructure.retrieval import (
    DeterministicLocalEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    PgVectorKnowledgeStore,
    chunk_text,
)
from openinsure.infrastructure.storage import LocalFsStorageAdapter, MinioS3StorageAdapter, sanitize_storage_key

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
async def pg_db() -> PostgresDatabaseAdapter:
    db = PostgresDatabaseAdapter("sqlite+aiosqlite:///:memory:")
    await db.create_all_tables()
    yield db
    await db.dispose()


# ---------------------------------------------------------------------------
# Chunking & Embeddings
# ---------------------------------------------------------------------------


class TestChunking:
    def test_chunk_text_respects_boundaries_and_overlap(self) -> None:
        assert chunk_text("") == []
        assert chunk_text("short policy clause") == ["short policy clause"]

        long_text = "\n\n".join(f"Section {i}: Ransomware coverage requires MFA and EDR controls." for i in range(25))
        chunks = chunk_text(long_text, chunk_size=250, overlap=40)
        assert len(chunks) > 3
        assert all(len(c) <= 260 for c in chunks)


@pytest.mark.asyncio
class TestEmbeddingsAndPgVectorRAG:
    async def test_openai_compatible_embedding_provider(self) -> None:
        def handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"index": 1, "embedding": [0.0, 1.0]},
                        {"index": 0, "embedding": [1.0, 0.0]},
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            emb = OpenAICompatibleEmbeddingProvider(
                base_url="http://tei.local:8080/v1",
                model="bge-m3",
                http_client=client,
            )
            vecs = await emb.embed_texts(["first", "second"])
        assert vecs == [[1.0, 0.0], [0.0, 1.0]]

    async def test_pgvector_hybrid_search_provenance_effective_dates_and_product_sync(
        self, pg_db: PostgresDatabaseAdapter
    ) -> None:
        store = PgVectorKnowledgeStore(pg_db, embedding_provider=DeterministicLocalEmbeddingProvider(32))

        await store.upsert_document(
            doc_id="guide-mfa",
            category="guideline",
            title="Cyber MFA Underwriting Guideline",
            content="All cyber insurance applicants must enforce multi-factor authentication (MFA) on email and VPN.",
            line_of_business="cyber",
            source_ref="guidelines/cyber-mfa.yaml",
            effective_from=datetime.now(UTC) - timedelta(days=10),
        )
        await store.upsert_document(
            doc_id="guide-future",
            category="guideline",
            title="Future 2030 Guideline",
            content="Future MFA rule not yet effective.",
            line_of_business="cyber",
            effective_from=datetime.now(UTC) + timedelta(days=365),
        )

        res = await store.search("MFA cyber email", category="guideline", as_of=datetime.now(UTC), top=5)
        assert res["provider"] == "pgvector_hybrid"
        assert len(res["results"]) == 1
        top_hit = res["results"][0]
        assert top_hit["document_id"] == "guide-mfa"
        assert top_hit["source_ref"] == "guidelines/cyber-mfa.yaml"
        assert top_hit["score"] > 0

        # Product sync + deletion
        synced = await store.sync_product({"id": "cyber-pro", "name": "Cyber Pro", "line_of_business": "cyber"})
        assert synced["chunks_indexed"] >= 1
        prod_hits = await store.search("Cyber Pro", category="product")
        assert len(prod_hits["results"]) == 1

        assert await store.delete_document("product:cyber-pro") is True
        after_del = await store.search("Cyber Pro", category="product")
        assert after_del["results"] == []


# ---------------------------------------------------------------------------
# ObjectStorage (LocalFS & MinIO/S3)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestObjectStorage:
    async def test_local_fs_lifecycle_and_traversal_protection(self, tmp_path: Path) -> None:
        storage = LocalFsStorageAdapter(tmp_path)
        assert sanitize_storage_key("../../etc/passwd") == "etc/passwd"

        uploaded = await storage.upload("sub-1/application.pdf", b"%PDF-1.4 sample", content_type="application/pdf")
        assert uploaded.backend == "local_fs"
        assert uploaded.size_bytes == 15
        assert await storage.exists("sub-1/application.pdf") is True
        assert await storage.download("sub-1/application.pdf") == b"%PDF-1.4 sample"

        listed = await storage.list_objects(prefix="sub-1")
        assert len(listed) == 1
        assert listed[0].key == "sub-1/application.pdf"

        url = await storage.generate_presigned_url("sub-1/application.pdf")
        assert url is not None
        assert "sub-1/application.pdf" in url

        assert await storage.delete("sub-1/application.pdf") is True
        assert await storage.exists("sub-1/application.pdf") is False

    async def test_minio_s3_adapter_operations(self) -> None:
        fake_s3 = MagicMock()
        fake_s3.get_object.return_value = {"Body": io.BytesIO(b"hello-minio")}
        fake_s3.list_objects_v2.return_value = {"Contents": [{"Key": "docs/a.pdf", "Size": 11}]}
        fake_s3.generate_presigned_url.return_value = "http://minio:9000/openinsure-documents/docs/a.pdf?sig=1"

        adapter = MinioS3StorageAdapter(
            endpoint_url="http://minio:9000",
            access_key="test-key",
            secret_key="test-secret",  # noqa: S106
            s3_client=fake_s3,
        )
        obj = await adapter.upload("docs/a.pdf", b"hello-minio", content_type="application/pdf")
        assert obj.backend == "minio"
        assert await adapter.download("docs/a.pdf") == b"hello-minio"
        assert len(await adapter.list_objects("docs")) == 1
        assert "minio:9000" in (await adapter.generate_presigned_url("docs/a.pdf") or "")
        assert await adapter.delete("docs/a.pdf") is True


# ---------------------------------------------------------------------------
# OCR Providers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestOcrProviders:
    async def test_local_text_ocr_provider(self) -> None:
        ocr = LocalTextOcrProvider()
        res = await ocr.extract(
            b"Policy Number: POL-2026-001\nLimit: $1,000,000", filename="policy.txt", content_type="text/plain"
        )
        assert res.provider == "local_text"
        assert "POL-2026-001" in res.text
        assert res.needs_human_review is False

    async def test_http_ocr_provider_low_confidence_flags_review(self) -> None:
        def handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"text": "Blurry scan", "confidence": 0.45, "pages": ["Blurry scan"]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            ocr = HttpOcrProvider(endpoint_url="http://paddleocr:8080/ocr", http_client=client)
            res = await ocr.extract(b"img-bytes", filename="scan.png", content_type="image/png")

        assert res.provider == "http_ocr"
        assert res.confidence == pytest.approx(0.45)
        assert res.needs_human_review is True

    async def test_vlm_ocr_provider(self) -> None:
        def handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "ACORD 125 Application - Acme Corp"}}]},
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            ocr = VlmOcrProvider(base_url="http://vllm:8000/v1", model="qwen2.5-vl", http_client=client)
            res = await ocr.extract(b"png-bytes", filename="acord.png", content_type="image/png")

        assert res.provider == "vlm_ocr"
        assert "ACORD 125" in res.text
        assert res.needs_human_review is False


# ---------------------------------------------------------------------------
# Factory routing
# ---------------------------------------------------------------------------


class TestM4FactoryRouting:
    def test_factory_selects_pgvector_minio_and_http_ocr(self) -> None:
        clear_factory_caches()
        fake_settings = Settings(
            storage_mode="selfhosted",
            postgres_url="sqlite+aiosqlite:///:memory:",
            s3_endpoint_url="http://minio:9000",
            ocr_endpoint_url="http://paddleocr:8080/ocr",
        )
        with patch("openinsure.infrastructure.factory.get_settings", return_value=fake_settings):
            assert isinstance(get_search_adapter(), PgVectorKnowledgeStore)
            assert isinstance(get_object_storage(), MinioS3StorageAdapter)
            assert isinstance(get_ocr_provider(), HttpOcrProvider)
        clear_factory_caches()
