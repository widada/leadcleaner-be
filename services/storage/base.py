"""
LeadCleaner AI - Storage Service Base
Abstract base class for storage operations.
"""

from abc import ABC, abstractmethod
from typing import BinaryIO

from models.job import JobFile


class StorageService(ABC):
    """Abstract base class for file storage operations."""

    @abstractmethod
    async def save_upload(
        self,
        file: BinaryIO,
        filename: str,
        content_type: str,
    ) -> JobFile:
        """
        Save an uploaded file.

        Args:
            file: File-like object to save
            filename: Original filename
            content_type: MIME type

        Returns:
            JobFile with storage details
        """
        pass

    @abstractmethod
    async def get_local_path(self, job_file: JobFile) -> str:
        """
        Get local filesystem path for a file.
        For S3, this downloads to a temp file.

        Args:
            job_file: JobFile object with storage info

        Returns:
            Absolute local filesystem path
        """
        pass

    @abstractmethod
    async def delete(self, job_file: JobFile) -> bool:
        """
        Delete a file from storage.

        Args:
            job_file: JobFile object with storage info

        Returns:
            True if deleted, False otherwise
        """
        pass

    @abstractmethod
    def get_download_url(self, path: str) -> str:
        """
        Get a download URL for a file.

        Args:
            path: File path in storage

        Returns:
            URL for downloading the file
        """
        pass

    @abstractmethod
    async def save_export(
        self,
        content: bytes,
        filename: str,
    ) -> tuple[str, int]:
        """
        Save export file.

        Args:
            content: File content as bytes
            filename: Filename to save as

        Returns:
            Tuple of (path, size_bytes)
        """
        pass


class StorageServiceSync(ABC):
    """Sync version for Celery workers."""

    @abstractmethod
    def get_local_path(self, job_file: JobFile) -> str:
        """Get local filesystem path for a file (sync version)."""
        pass

    @abstractmethod
    def save_export(
        self,
        content: bytes,
        filename: str,
    ) -> tuple[str, int]:
        """Save export file (sync version)."""
        pass

    @abstractmethod
    def get_download_url(self, path: str) -> str:
        """Get download URL for a file."""
        pass
