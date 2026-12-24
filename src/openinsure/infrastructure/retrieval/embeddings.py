"""OpenAI-compatible embedding provider (vLLM / TEI / Ollama / OpenAI / BGE API)."""

from __future__ import annotations

import hashlib
import math
from typing import Any

import httpx

from openinsure.infrastructure.retrieval.base import EmbeddingProvider


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    """Calls any OpenAI-compatible ``/embeddings`` endpoint asynchronously."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str = "text-embedding-3-small",
        api_key: str = "",
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._client = http_client

    @property
    def is_available(self) -> bool:
        return bool(self._base_url and self._model)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.is_available:
            msg = "Embedding provider requires base_url and model"
            raise RuntimeError(msg)

        url = f"{self._base_url}/embeddings"
        payload: dict[str, Any] = {"model": self._model, "input": texts}

        if self._client is not None:
            resp = await self._client.post(url, json=payload, headers=self._headers(), timeout=self._timeout)
            resp.raise_for_status()
            data = resp.json()
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(url, json=payload, headers=self._headers())
                resp.raise_for_status()
                data = resp.json()

        items = sorted(data.get("data", []), key=lambda item: item.get("index", 0))
        return [[float(x) for x in item["embedding"]] for item in items]


class DeterministicLocalEmbeddingProvider(EmbeddingProvider):
    """Lightweight deterministic bag-of-tokens embedding for offline tests when no server is configured."""

    def __init__(self, dimensions: int = 64) -> None:
        self._dims = max(8, dimensions)

    @property
    def is_available(self) -> bool:
        return True

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dims
            for token in text.lower().split():
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:2], "big") % self._dims
                sign = 1.0 if (digest[2] % 2 == 0) else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors
