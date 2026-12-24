"""Object storage adapters (MinIO/S3, LocalFS, Azure Blob)."""

from openinsure.infrastructure.storage.base import ObjectStorage, StoredObject, sanitize_storage_key
from openinsure.infrastructure.storage.local_fs import LocalFsStorageAdapter
from openinsure.infrastructure.storage.s3_minio import MinioS3StorageAdapter

__all__ = [
    "LocalFsStorageAdapter",
    "MinioS3StorageAdapter",
    "ObjectStorage",
    "StoredObject",
    "sanitize_storage_key",
]
