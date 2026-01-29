"""
LeadCleaner AI - Local Storage Service
Local filesystem implementation of storage.
"""

import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

import aiofiles

from app.config import settings
from app.exceptions import StorageError, FileNotFoundError as AppFileNotFoundError
from models.job import JobFile
from services.storage.base import StorageService, StorageServiceSync


class LocalStorage(StorageService):
    """Local filesystem storage implementation (async)."""

    def __init__(self):
        self.upload_dir = Path(settings.upload_dir).resolve()
        self.export_dir = Path(settings.export_dir).resolve()

        # Ensure directories exist
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.export_dir.mkdir(parents=True, exist_ok=True)

    async def save_upload(
        self,
        file: BinaryIO,
        filename: str,
        content_type: str,
    ) -> JobFile:
        """Save uploaded file to local storage."""
        try:
            # Generate unique filename
            ext = Path(filename).suffix or ".csv"
            unique_name = f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}{ext}"
            file_path = self.upload_dir / unique_name

            # Read content and get size
            content = file.read()
            size_bytes = len(content)

            # Check size limit
            if size_bytes > settings.max_upload_size_bytes:
                from app.exceptions import FileTooLargeError
                raise FileTooLargeError(size_bytes, settings.max_upload_size_bytes)

            # Write file
            async with aiofiles.open(file_path, "wb") as f:
                await f.write(content)

            return JobFile(
                storage="local",
                path=str(file_path),
                original_name=filename,
                mime_type=content_type,
                size_bytes=size_bytes,
            )

        except Exception as e:
            if isinstance(e, StorageError):
                raise
            raise StorageError(f"Failed to save upload: {str(e)}")

    async def get_local_path(self, job_file: JobFile) -> str:
        """Get local path for a file."""
        if job_file.storage != "local":
            raise StorageError(f"Unsupported storage type: {job_file.storage}")

        path = Path(job_file.path)
        if not path.exists():
            raise AppFileNotFoundError(job_file.path)

        return str(path.resolve())

    async def delete(self, job_file: JobFile) -> bool:
        """Delete file from local storage."""
        try:
            path = Path(job_file.path)
            if path.exists():
                path.unlink()
                return True
            return False
        except Exception:
            return False

    def get_download_url(self, path: str) -> str:
        """Get download URL for local file."""
        # For local storage, return a relative path for the API to serve
        filename = Path(path).name
        if "exports" in path:
            return f"/downloads/exports/{filename}"
        return f"/downloads/uploads/{filename}"

    async def save_export(
        self,
        content: bytes,
        filename: str,
    ) -> tuple[str, int]:
        """Save export file."""
        try:
            file_path = self.export_dir / filename
            size_bytes = len(content)

            async with aiofiles.open(file_path, "wb") as f:
                await f.write(content)

            return str(file_path), size_bytes

        except Exception as e:
            raise StorageError(f"Failed to save export: {str(e)}")


class LocalStorageSync(StorageServiceSync):
    """Local filesystem storage implementation (sync, for Celery)."""

    def __init__(self):
        self.upload_dir = Path(settings.upload_dir).resolve()
        self.export_dir = Path(settings.export_dir).resolve()

        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def get_local_path(self, job_file: JobFile) -> str:
        """Get local path for a file."""
        if job_file.storage != "local":
            raise StorageError(f"Unsupported storage type: {job_file.storage}")

        path = Path(job_file.path)
        if not path.exists():
            raise AppFileNotFoundError(job_file.path)

        return str(path.resolve())

    def save_export(
        self,
        content: bytes,
        filename: str,
    ) -> tuple[str, int]:
        """Save export file."""
        try:
            file_path = self.export_dir / filename
            size_bytes = len(content)

            with open(file_path, "wb") as f:
                f.write(content)

            return str(file_path), size_bytes

        except Exception as e:
            raise StorageError(f"Failed to save export: {str(e)}")

    def get_download_url(self, path: str) -> str:
        """Get download URL for local file."""
        filename = Path(path).name
        if "exports" in path:
            return f"/downloads/exports/{filename}"
        return f"/downloads/uploads/{filename}"


# Factory function
def get_storage_service() -> LocalStorage:
    """Get storage service instance."""
    # For MVP, always return local storage
    # Can be extended to return S3Storage based on settings.storage_type
    return LocalStorage()


def get_storage_service_sync() -> LocalStorageSync:
    """Get sync storage service instance for Celery."""
    return LocalStorageSync()
