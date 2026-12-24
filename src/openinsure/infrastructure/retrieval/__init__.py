"""Hybrid knowledge retrieval package (pgvector + FTS + embeddings + chunking)."""

from openinsure.infrastructure.retrieval.base import EmbeddingProvider, KnowledgeSearchResult
from openinsure.infrastructure.retrieval.chunking import chunk_text
from openinsure.infrastructure.retrieval.embeddings import (
    DeterministicLocalEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
)
from openinsure.infrastructure.retrieval.pgvector_store import PgVectorKnowledgeStore

__all__ = [
    "DeterministicLocalEmbeddingProvider",
    "EmbeddingProvider",
    "KnowledgeSearchResult",
    "OpenAICompatibleEmbeddingProvider",
    "PgVectorKnowledgeStore",
    "chunk_text",
]
