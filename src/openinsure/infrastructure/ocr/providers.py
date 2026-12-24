"""Concrete OCR providers: HTTP (PaddleOCR / MinerU), VLM (Vision LLM), and LocalText (pypdf/UTF-8)."""

from __future__ import annotations

import asyncio
import base64
import io
from typing import Any

import httpx

from openinsure.infrastructure.ocr.base import OcrProvider, OcrResult

_REVIEW_THRESHOLD = 0.75


class LocalTextOcrProvider(OcrProvider):
    """Extracts text locally from PDFs (via optional ``pypdf``) or plain-text/XML/JSON files."""

    @property
    def provider_name(self) -> str:
        return "local_text"

    async def extract(
        self,
        content: bytes,
        *,
        filename: str = "document.pdf",
        content_type: str = "application/pdf",
    ) -> OcrResult:
        is_pdf = content_type == "application/pdf" or filename.lower().endswith(".pdf") or content.startswith(b"%PDF")
        if is_pdf:
            pages = await asyncio.to_thread(self._extract_pdf_pages, content)
            text = "\n\n".join(pages).strip()
            confidence = 0.85 if len(text) >= 20 else 0.25
            return OcrResult(
                text=text,
                provider=self.provider_name,
                confidence=confidence,
                needs_human_review=confidence < _REVIEW_THRESHOLD,
                pages=pages,
                metadata={"filename": filename, "page_count": len(pages)},
            )

        decoded = content.decode("utf-8", errors="replace").strip()
        confidence = 0.9 if decoded else 0.0
        return OcrResult(
            text=decoded,
            provider=self.provider_name,
            confidence=confidence,
            needs_human_review=confidence < _REVIEW_THRESHOLD,
            pages=[decoded] if decoded else [],
            metadata={"filename": filename},
        )

    @staticmethod
    def _extract_pdf_pages(content: bytes) -> list[str]:
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(content))
            return [(page.extract_text() or "").strip() for page in reader.pages]
        except Exception:
            fallback = content.decode("latin-1", errors="ignore")
            return [fallback] if fallback.strip() else []


class HttpOcrProvider(OcrProvider):
    """Calls an external PaddleOCR or MinerU HTTP OCR microservice."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        api_key: str = "",
        timeout_seconds: float = 60.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._endpoint = endpoint_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._client = http_client

    @property
    def provider_name(self) -> str:
        return "http_ocr"

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    async def extract(
        self,
        content: bytes,
        *,
        filename: str = "document.pdf",
        content_type: str = "application/pdf",
    ) -> OcrResult:
        files = {"file": (filename, content, content_type)}
        if self._client is not None:
            resp = await self._client.post(self._endpoint, files=files, headers=self._headers(), timeout=self._timeout)
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(self._endpoint, files=files, headers=self._headers())
                resp.raise_for_status()
                data = resp.json()

        text = str(data.get("text") or data.get("markdown") or "")
        pages = (
            [str(p) for p in data.get("pages", [])] if isinstance(data.get("pages"), list) else ([text] if text else [])
        )
        raw_conf = data.get("confidence", 0.8 if text else 0.0)
        confidence = max(0.0, min(1.0, float(raw_conf)))
        return OcrResult(
            text=text,
            provider=self.provider_name,
            confidence=confidence,
            needs_human_review=confidence < _REVIEW_THRESHOLD or not text,
            pages=pages,
            extracted_fields=dict(data.get("fields", {})) if isinstance(data.get("fields"), dict) else {},
            metadata={"filename": filename, "endpoint": self._endpoint},
        )


class VlmOcrProvider(OcrProvider):
    """Extracts document text via an OpenAI-compatible multimodal Vision LLM (e.g. Qwen2.5-VL / GPT-4o)."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_seconds: float = 90.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._client = http_client

    @property
    def provider_name(self) -> str:
        return "vlm_ocr"

    async def extract(
        self,
        content: bytes,
        *,
        filename: str = "document.png",
        content_type: str = "image/png",
    ) -> OcrResult:
        b64 = base64.b64encode(content).decode("ascii")
        data_uri = f"data:{content_type};base64,{b64}"
        payload = {
            "model": self._model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Extract all visible text accurately from this insurance document.",
                        },
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }
            ],
            "temperature": 0.0,
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        url = f"{self._base_url}/chat/completions"
        if self._client is not None:
            resp = await self._client.post(url, json=payload, headers=headers, timeout=self._timeout)
            resp.raise_for_status()
            data = resp.json()
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()

        choices = data.get("choices") or []
        text = str((choices[0].get("message") or {}).get("content") or "") if choices else ""
        confidence = 0.82 if text.strip() else 0.0
        return OcrResult(
            text=text.strip(),
            provider=self.provider_name,
            confidence=confidence,
            needs_human_review=confidence < _REVIEW_THRESHOLD or not text.strip(),
            pages=[text.strip()] if text.strip() else [],
            metadata={"filename": filename, "model": self._model},
        )
