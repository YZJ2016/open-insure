"""Backend-agnostic ObjectStorage interface with path-traversal protection."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

_SAFE_KEY_RE = re.compile(r"[^a-zA-Z0-9._/\-]")


def sanitize_storage_key(key: str) -> str:
    """Normalize and reject path-traversal segments in an object storage key."""
    cleaned = key.replace("\\", "/").lstrip("/")
    parts = [p for p in cleaned.split("/") if p and p not in {".", ".."}]
    if not parts:
        msg = f"Invalid storage key: '{key}'"
        raise ValueError(msg)
    return "/".join(_SAFE_KEY_RE.sub("_", p) for p in parts)


@dataclass
class StoredObject:
    """Metadata describing an uploaded object."""

    key: str
    backend: str
    size_bytes: int
    content_type: str = "application/octet-stream"
    metadata: dict[str, Any] = field(default_factory=dict)


class ObjectStorage(ABC):
    """Abstract interface for object storage backends (MinIO/S3, LocalFS, Azure Blob)."""

    @property
    @abstractmethod
    def backend_name(self) -> str: ...

    @abstractmethod
    async def upload(
        self,
        key: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> StoredObject: ...

    @abstractmethod
    async def download(self, key: str) -> bytes: ...

    @abstractmethod
    async def delete(self, key: str) -> bool: ...

    @abstractmethod
    async def exists(self, key: str) -> bool: ...

    @abstractmethod
    async def list_objects(self, prefix: str = "") -> list[StoredObject]: ...

    @abstractmethod
    async def generate_presigned_url(self, key: str, *, expires_seconds: int = 3600) -> str | None: ...
