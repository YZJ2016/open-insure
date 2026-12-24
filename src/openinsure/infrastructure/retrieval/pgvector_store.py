"""PostgreSQL JSONB + pgvector + FTS hybrid knowledge store with RRF fusion and provenance."""

from __future__ import annotations

import json
import math
import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from sqlalchemy import delete, select

from openinsure.infrastructure.postgres.models import KnowledgeChunkRow, KnowledgeDocumentRow
from openinsure.infrastructure.postgres.repositories.base import normalize_json_dict, parse_dt
from openinsure.infrastructure.retrieval.base import EmbeddingProvider, KnowledgeSearchResult
from openinsure.infrastructure.retrieval.chunking import chunk_text

if TYPE_CHECKING:
    from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_\u4e00-\u9fff]+")


def _tokenize(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN_RE.findall(text or "")}


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class PgVectorKnowledgeStore:
    """Replaces Azure Cosmos DB NoSQL + Azure AI Search with PostgreSQL JSONB + pgvector + FTS."""

    def __init__(
        self,
        db: PostgresDatabaseAdapter,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        chunk_size: int = 800,
        chunk_overlap: int = 120,
    ) -> None:
        self._db = db
        self._embeddings = embedding_provider
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap

    async def upsert_document(
        self,
        *,
        doc_id: str | None = None,
        category: str,
        title: str,
        content: str,
        line_of_business: str | None = None,
        source_ref: str | None = None,
        effective_from: datetime | str | None = None,
        effective_to: datetime | str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Store/update a knowledge document, chunk it, and compute embeddings."""
        did = str(doc_id or uuid4())
        now = datetime.now(UTC)
        chunks = chunk_text(content, chunk_size=self._chunk_size, overlap=self._chunk_overlap)
        vectors: list[list[float] | None] = [None] * len(chunks)
        if chunks and self._embeddings is not None and self._embeddings.is_available:
            embedded = await self._embeddings.embed_texts(chunks)
            vectors = list(embedded)

        meta = normalize_json_dict(metadata or {})
        eff_from = parse_dt(effective_from)
        eff_to = parse_dt(effective_to)

        async with self._db.session() as sess:
            existing = (
                await sess.execute(select(KnowledgeDocumentRow).where(KnowledgeDocumentRow.id == did))
            ).scalar_one_or_none()
            if existing is None:
                row = KnowledgeDocumentRow(
                    id=did,
                    version=1,
                    category=category,
                    title=title,
                    line_of_business=line_of_business,
                    source_ref=source_ref or f"knowledge://{category}/{did}",
                    effective_from=eff_from,
                    effective_to=eff_to,
                    content=content,
                    data=meta,
                    created_at=now,
                    updated_at=now,
                )
                sess.add(row)
            else:
                existing.category = category
                existing.title = title
                existing.line_of_business = line_of_business
                existing.source_ref = source_ref or existing.source_ref
                existing.effective_from = eff_from
                existing.effective_to = eff_to
                existing.content = content
                existing.data = meta
                existing.version += 1
                existing.updated_at = now
                existing.deleted_at = None
                await sess.execute(delete(KnowledgeChunkRow).where(KnowledgeChunkRow.document_id == did))

            await sess.flush()
            for idx, piece in enumerate(chunks):
                sess.add(
                    KnowledgeChunkRow(
                        id=f"{did}:chunk:{idx}",
                        document_id=did,
                        chunk_index=idx,
                        content=piece,
                        metadata_json={
                            "category": category,
                            "title": title,
                            "line_of_business": line_of_business,
                            "source_ref": source_ref or f"knowledge://{category}/{did}",
                            **meta,
                        },
                        embedding=vectors[idx] if idx < len(vectors) else None,
                    )
                )
            await sess.flush()

        return {"id": did, "title": title, "category": category, "chunks_indexed": len(chunks)}

    async def delete_document(self, doc_id: str) -> bool:
        async with self._db.session() as sess:
            await sess.execute(delete(KnowledgeChunkRow).where(KnowledgeChunkRow.document_id == str(doc_id)))
            res = await sess.execute(delete(KnowledgeDocumentRow).where(KnowledgeDocumentRow.id == str(doc_id)))
            return bool(res.rowcount)

    async def sync_product(self, product: dict[str, Any]) -> dict[str, Any]:
        """Index or update an insurance product definition into the hybrid knowledge store."""
        pid = str(product.get("id") or product.get("code") or uuid4())
        name = str(product.get("name") or pid)
        lob = product.get("line_of_business") or product.get("lob")
        content = f"Product: {name}\nLine of Business: {lob}\nDetails:\n{json.dumps(product, default=str)}"
        return await self.upsert_document(
            doc_id=f"product:{pid}",
            category="product",
            title=name,
            content=content,
            line_of_business=str(lob) if lob else None,
            source_ref=f"product://{pid}",
            effective_from=product.get("effective_date"),
            metadata={"product_id": pid, "code": product.get("code")},
        )

    async def search(
        self,
        query: str,
        *,
        category: str | None = None,
        line_of_business: str | None = None,
        as_of: datetime | str | None = None,
        top: int = 10,
        filters: str | None = None,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        """Hybrid search combining lexical overlap and vector cosine similarity via RRF."""
        if not category and filters and "category eq '" in filters:
            category = filters.split("category eq '", 1)[1].split("'", 1)[0]

        query_vec: list[float] | None = None
        if self._embeddings is not None and self._embeddings.is_available:
            query_vec = await self._embeddings.embed_query(query)

        query_tokens = _tokenize(query)
        target_dt = parse_dt(as_of) if as_of else None

        async with self._db.session() as sess:
            stmt = (
                select(KnowledgeChunkRow, KnowledgeDocumentRow)
                .join(KnowledgeDocumentRow, KnowledgeChunkRow.document_id == KnowledgeDocumentRow.id)
                .where(KnowledgeDocumentRow.deleted_at.is_(None))
            )
            if category:
                stmt = stmt.where(KnowledgeDocumentRow.category == category)
            if line_of_business:
                stmt = stmt.where(KnowledgeDocumentRow.line_of_business == line_of_business)
            rows = (await sess.execute(stmt)).all()

        candidates: list[tuple[KnowledgeChunkRow, KnowledgeDocumentRow, float, float]] = []
        for chunk, doc in rows:
            if target_dt is not None:
                eff_from = parse_dt(doc.effective_from)
                eff_to = parse_dt(doc.effective_to)
                if eff_from and eff_from > target_dt:
                    continue
                if eff_to and eff_to < target_dt:
                    continue

            chunk_tokens = _tokenize(f"{doc.title} {chunk.content}")
            lexical_score = (len(query_tokens & chunk_tokens) / max(1, len(query_tokens))) if query_tokens else 0.0
            vector_score = _cosine_similarity(query_vec, chunk.embedding) if (query_vec and chunk.embedding) else 0.0

            if lexical_score > 0.0 or vector_score > 0.0:
                candidates.append((chunk, doc, lexical_score, vector_score))

        # Reciprocal Rank Fusion (k = 60)
        k_rrf = 60.0
        lex_ranked = {c[0].id: rank for rank, c in enumerate(sorted(candidates, key=lambda x: x[2], reverse=True), 1)}
        vec_ranked = {c[0].id: rank for rank, c in enumerate(sorted(candidates, key=lambda x: x[3], reverse=True), 1)}

        results: list[KnowledgeSearchResult] = []
        for chunk, doc, lex_s, vec_s in candidates:
            rrf = (1.0 / (k_rrf + lex_ranked[chunk.id]) if lex_s > 0 else 0.0) + (
                1.0 / (k_rrf + vec_ranked[chunk.id]) if vec_s > 0 else 0.0
            )
            results.append(
                KnowledgeSearchResult(
                    id=chunk.id,
                    document_id=doc.id,
                    title=doc.title,
                    content=chunk.content,
                    category=doc.category,
                    source_ref=doc.source_ref or f"knowledge://{doc.category}/{doc.id}",
                    score=rrf,
                    chunk_index=chunk.chunk_index,
                    metadata=dict(chunk.metadata_json or {}),
                )
            )

        results.sort(key=lambda r: r.score, reverse=True)
        top_results = [r.to_dict() for r in results[: max(1, top)]]
        return {"results": top_results, "total": len(results), "provider": "pgvector_hybrid"}
