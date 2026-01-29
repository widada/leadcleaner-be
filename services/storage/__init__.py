"""LeadCleaner AI - Storage Service module."""

from services.storage.base import StorageService
from services.storage.local import LocalStorage

__all__ = ["StorageService", "LocalStorage"]
