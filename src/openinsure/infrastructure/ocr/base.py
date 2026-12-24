"""Backend-agnostic OCR provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class OcrResult:
    """Normalized OCR extraction result with explicit confidence and human-review flag."""

    text: str
    provider: str
    confidence: float
    needs_human_review: bool
    pages: list[str] = field(default_factory=list)
    extracted_fields: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "provider": self.provider,
            "confidence": round(self.confidence, 4),
            "needs_human_review": self.needs_human_review,
            "pages": self.pages,
            "extracted_fields": self.extracted_fields,
            "metadata": self.metadata,
        }


class OcrProvider(ABC):
    """Abstract interface for document OCR / text extraction providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str: ...

    @abstractmethod
    async def extract(
        self,
        content: bytes,
        *,
        filename: str = "document.pdf",
        content_type: str = "application/pdf",
    ) -> OcrResult: ...
