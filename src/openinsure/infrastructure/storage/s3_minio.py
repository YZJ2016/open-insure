"""MinIO / S3-compatible ObjectStorage adapter backed by boto3."""

from __future__ import annotations

import asyncio
from typing import Any

from openinsure.infrastructure.exceptions import ProviderDependencyMissingError
from openinsure.infrastructure.storage.base import ObjectStorage, StoredObject, sanitize_storage_key


class MinioS3StorageAdapter(ObjectStorage):
    """S3-compatible object storage adapter for MinIO, AWS S3, Ceph RGW, or Aliyun OSS S3 gateway."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        bucket_name: str = "openinsure-documents",
        region: str = "us-east-1",
        s3_client: Any | None = None,
    ) -> None:
        self._endpoint_url = endpoint_url
        self._access_key = access_key
        self._secret_key = secret_key
        self._bucket = bucket_name
        self._region = region
        self._client = s3_client

    @property
    def backend_name(self) -> str:
        return "minio"

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            import boto3
        except ImportError as exc:
            raise ProviderDependencyMissingError(
                "boto3 is required for MinIO/S3 storage. Install with: pip install -e '.[selfhosted]'"
            ) from exc

        self._client = boto3.client(
            "s3",
            endpoint_url=self._endpoint_url or None,
            aws_access_key_id=self._access_key or None,
            aws_secret_access_key=self._secret_key or None,
            region_name=self._region,
        )
        return self._client

    async def ensure_bucket(self) -> None:
        client = self._get_client()

        def _ensure() -> None:
            try:
                client.head_bucket(Bucket=self._bucket)
            except Exception:
                client.create_bucket(Bucket=self._bucket)

        await asyncio.to_thread(_ensure)

    async def upload(
        self,
        key: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> StoredObject:
        safe_key = sanitize_storage_key(key)
        client = self._get_client()

        def _put() -> None:
            client.put_object(
                Bucket=self._bucket,
                Key=safe_key,
                Body=data,
                ContentType=content_type,
                Metadata=metadata or {},
            )

        await asyncio.to_thread(_put)
        return StoredObject(
            key=safe_key,
            backend=self.backend_name,
            size_bytes=len(data),
            content_type=content_type,
            metadata=dict(metadata or {}),
        )

    async def download(self, key: str) -> bytes:
        safe_key = sanitize_storage_key(key)
        client = self._get_client()

        def _get() -> bytes:
            obj = client.get_object(Bucket=self._bucket, Key=safe_key)
            return bytes(obj["Body"].read())

        return await asyncio.to_thread(_get)

    async def delete(self, key: str) -> bool:
        safe_key = sanitize_storage_key(key)
        client = self._get_client()

        def _del() -> bool:
            client.delete_object(Bucket=self._bucket, Key=safe_key)
            return True

        return await asyncio.to_thread(_del)

    async def exists(self, key: str) -> bool:
        safe_key = sanitize_storage_key(key)
        client = self._get_client()

        def _head() -> bool:
            try:
                client.head_object(Bucket=self._bucket, Key=safe_key)
                return True
            except Exception:
                return False

        return await asyncio.to_thread(_head)

    async def list_objects(self, prefix: str = "") -> list[StoredObject]:
        safe_prefix = sanitize_storage_key(prefix) if prefix.strip("/") else ""
        client = self._get_client()

        def _list() -> list[StoredObject]:
            resp = client.list_objects_v2(Bucket=self._bucket, Prefix=safe_prefix)
            return [
                StoredObject(
                    key=str(item["Key"]),
                    backend=self.backend_name,
                    size_bytes=int(item.get("Size", 0)),
                )
                for item in resp.get("Contents", [])
            ]

        return await asyncio.to_thread(_list)

    async def generate_presigned_url(self, key: str, *, expires_seconds: int = 3600) -> str | None:
        safe_key = sanitize_storage_key(key)
        client = self._get_client()

        def _sign() -> str:
            return str(
                client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": self._bucket, "Key": safe_key},
                    ExpiresIn=expires_seconds,
                )
            )

        return await asyncio.to_thread(_sign)
