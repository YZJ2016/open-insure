"""Abstract retrieval, embedding, and hybrid knowledge store interfaces."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class KnowledgeSearchResult:
    """Single retrieved knowledge chunk with provenance and fusion score."""

    id: str
    document_id: str
    title: str
    content: str
    category: str
    source_ref: str
    score: float
    chunk_index: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "document_id": self.document_id,
            "title": self.title,
            "content": self.content,
            "category": self.category,
            "source": self.source_ref,
            "source_ref": self.source_ref,
            "chunk_index": self.chunk_index,
            "score": round(self.score, 6),
            "metadata": self.metadata,
        }


class EmbeddingProvider(ABC):
    """Abstract text embedding provider."""

    @property
    @abstractmethod
    def is_available(self) -> bool: ...

    @abstractmethod
    async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self.embed_texts([text])
        return vectors[0] if vectors else []
