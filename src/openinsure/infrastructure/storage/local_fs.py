"""Local filesystem ObjectStorage adapter with strict root-jail enforcement."""

from __future__ import annotations

import asyncio
from pathlib import Path

from openinsure.infrastructure.storage.base import ObjectStorage, StoredObject, sanitize_storage_key


class LocalFsStorageAdapter(ObjectStorage):
    """Stores document bytes on local disk under a configured root directory."""

    def __init__(self, root_dir: str | Path) -> None:
        self._root = Path(root_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def backend_name(self) -> str:
        return "local_fs"

    def _resolve_path(self, key: str) -> tuple[str, Path]:
        safe_key = sanitize_storage_key(key)
        target = (self._root / safe_key).resolve()
        if not target.is_relative_to(self._root):
            msg = f"Storage key escapes root directory: '{key}'"
            raise ValueError(msg)
        return safe_key, target

    async def upload(
        self,
        key: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> StoredObject:
        safe_key, target = self._resolve_path(key)

        def _write() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        await asyncio.to_thread(_write)
        return StoredObject(
            key=safe_key,
            backend=self.backend_name,
            size_bytes=len(data),
            content_type=content_type,
            metadata=dict(metadata or {}),
        )

    async def download(self, key: str) -> bytes:
        _, target = self._resolve_path(key)
        if not target.is_file():
            raise FileNotFoundError(f"Object not found: {key}")
        return await asyncio.to_thread(target.read_bytes)

    async def delete(self, key: str) -> bool:
        _, target = self._resolve_path(key)

        def _rm() -> bool:
            if target.is_file():
                target.unlink()
                return True
            return False

        return await asyncio.to_thread(_rm)

    async def exists(self, key: str) -> bool:
        _, target = self._resolve_path(key)
        return await asyncio.to_thread(target.is_file)

    async def list_objects(self, prefix: str = "") -> list[StoredObject]:
        safe_prefix = sanitize_storage_key(prefix) if prefix.strip("/") else ""

        def _walk() -> list[StoredObject]:
            results: list[StoredObject] = []
            for p in self._root.rglob("*"):
                if not p.is_file():
                    continue
                rel = p.relative_to(self._root).as_posix()
                if safe_prefix and not rel.startswith(safe_prefix):
                    continue
                results.append(
                    StoredObject(
                        key=rel,
                        backend=self.backend_name,
                        size_bytes=p.stat().st_size,
                    )
                )
            results.sort(key=lambda o: o.key)
            return results

        return await asyncio.to_thread(_walk)

    async def generate_presigned_url(self, key: str, *, expires_seconds: int = 3600) -> str | None:
        _ = expires_seconds
        safe_key, _ = self._resolve_path(key)
        return f"/api/v1/documents/download/{safe_key}"
