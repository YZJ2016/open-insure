"""Pluggable OCR providers (HTTP PaddleOCR/MinerU, VLM, LocalText)."""

from openinsure.infrastructure.ocr.base import OcrProvider, OcrResult
from openinsure.infrastructure.ocr.providers import (
    HttpOcrProvider,
    LocalTextOcrProvider,
    VlmOcrProvider,
)

__all__ = [
    "HttpOcrProvider",
    "LocalTextOcrProvider",
    "OcrProvider",
    "OcrResult",
    "VlmOcrProvider",
]
