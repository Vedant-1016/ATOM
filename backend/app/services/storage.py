from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings
from app.core.exceptions import StorageError


class StorageBackend(ABC):
    """Unified storage interface for free Cloudflare R2 (S3 API), MinIO, or local dev disk."""

    backend_name: str

    @abstractmethod
    def put_bytes(self, key: str, data: bytes, *, content_type: str = "application/pdf") -> str:
        raise NotImplementedError

    @abstractmethod
    def get_bytes(self, key: str) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def delete(self, key: str) -> None:
        raise NotImplementedError


def _validate_storage_key(key: str) -> str:
    clean = key.replace("\\", "/").lstrip("/")
    if not clean or ".." in Path(clean).parts:
        raise StorageError("Invalid storage key.", details={"key": key})
    return clean


class LocalStorageBackend(StorageBackend):
    backend_name = "local"

    def __init__(self, root_dir: str) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        clean = _validate_storage_key(key)
        target = (self.root / clean).resolve()
        if not str(target).startswith(str(self.root)):
            raise StorageError("Attempted path traversal in storage key.")
        return target

    def put_bytes(self, key: str, data: bytes, *, content_type: str = "application/pdf") -> str:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return _validate_storage_key(key)

    def get_bytes(self, key: str) -> bytes:
        target = self._resolve(key)
        if not target.exists():
            raise StorageError("Stored file not found.", details={"key": key})
        return target.read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve(key)
        if target.exists():
            target.unlink()


class S3StorageBackend(StorageBackend):
    """Compatible with Cloudflare R2 (permanent free tier: 10 GB, $0 egress) and MinIO."""

    backend_name = "s3"

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
    ) -> None:
        if not bucket or not access_key_id or not secret_access_key:
            raise StorageError(
                "S3/Cloudflare R2 credentials are incomplete. Configure S3_BUCKET_NAME, "
                "S3_ACCESS_KEY_ID, and S3_SECRET_ACCESS_KEY (or set STORAGE_BACKEND=local)."
            )
        self.bucket = bucket
        kwargs: dict[str, object] = {
            "service_name": "s3",
            "region_name": region or "auto",
            "aws_access_key_id": access_key_id,
            "aws_secret_access_key": secret_access_key,
        }
        if endpoint_url:
            kwargs["endpoint_url"] = endpoint_url
        self.client = boto3.client(**kwargs)

    def put_bytes(self, key: str, data: bytes, *, content_type: str = "application/pdf") -> str:
        clean = _validate_storage_key(key)
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=clean,
                Body=data,
                ContentType=content_type,
            )
            return clean
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Cloud storage upload failed: {exc}") from exc

    def get_bytes(self, key: str) -> bytes:
        clean = _validate_storage_key(key)
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=clean)
            return response["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Cloud storage download failed: {exc}") from exc

    def delete(self, key: str) -> None:
        clean = _validate_storage_key(key)
        try:
            self.client.delete_object(Bucket=self.bucket, Key=clean)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Cloud storage delete failed: {exc}") from exc


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3StorageBackend(
            bucket=settings.s3_bucket_name,
            endpoint_url=settings.s3_endpoint_url,
            region=settings.s3_region,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
        )
    return LocalStorageBackend(settings.storage_local_path)
