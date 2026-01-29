"""
LeadCleaner AI - Exports Repository
Database operations for exports collection.
"""

from datetime import datetime, timezone
from typing import Any, List, Optional

from bson import ObjectId

from db.mongo import get_collection, get_sync_collection, Collections
from models.enums import ExportStatus


class ExportsRepository:
    """Repository for exports collection (async)."""

    collection_name = Collections.EXPORTS

    @classmethod
    async def get_by_id(cls, export_id: str, user_id: Optional[str] = None) -> Optional[Any]:
        """Get export by ID."""
        collection = get_collection(cls.collection_name)

        query = {"_id": ObjectId(export_id)}
        if user_id:
            query["user_id"] = user_id

        doc = await collection.find_one(query)
        if doc:
            doc["id"] = str(doc["_id"])
            return _doc_to_export(doc)
        return None

    @classmethod
    async def create(
        cls,
        job_id: str,
        user_id: str,
        label_filter: Optional[str] = None,
    ) -> str:
        """Create a new export record."""
        collection = get_collection(cls.collection_name)

        doc = {
            "job_id": job_id,
            "user_id": user_id,
            "label_filter": label_filter,
            "status": ExportStatus.PENDING.value,
            "file_path": None,
            "row_count": None,
            "error": None,
            "created_at": datetime.now(timezone.utc),
            "completed_at": None,
        }

        result = await collection.insert_one(doc)
        return str(result.inserted_id)

    @classmethod
    async def get_by_job_id(cls, job_id: str) -> List[Any]:
        """Get all exports for a job."""
        collection = get_collection(cls.collection_name)

        cursor = collection.find({"job_id": job_id}).sort("created_at", -1)
        docs = await cursor.to_list(length=100)

        exports = []
        for doc in docs:
            doc["id"] = str(doc["_id"])
            exports.append(_doc_to_export(doc))

        return exports

    @classmethod
    async def update_status(
        cls,
        export_id: str,
        status: ExportStatus,
        error: Optional[str] = None,
    ) -> bool:
        """Update export status."""
        collection = get_collection(cls.collection_name)

        update_doc = {"status": status.value}
        if error:
            update_doc["error"] = error

        result = await collection.update_one(
            {"_id": ObjectId(export_id)},
            {"$set": update_doc}
        )
        return result.modified_count > 0

    @classmethod
    async def list_by_user(
        cls,
        user_id: str,
        job_id: Optional[str] = None,
        limit: int = 20,
    ) -> list[Any]:
        """List exports for a user."""
        collection = get_collection(cls.collection_name)

        query: dict[str, Any] = {"user_id": user_id}
        if job_id:
            query["job_id"] = job_id

        cursor = collection.find(query).sort("created_at", -1).limit(limit)
        docs = await cursor.to_list(length=limit)

        exports = []
        for doc in docs:
            doc["id"] = str(doc["_id"])
            exports.append(_doc_to_export(doc))

        return exports


class ExportsRepositorySync:
    """Repository for exports collection (sync, for Celery)."""

    collection_name = Collections.EXPORTS

    def __init__(self, mongo_client=None):
        self.mongo_client = mongo_client

    def get_by_id(self, export_id: str) -> Optional[Any]:
        """Get export by ID."""
        collection = get_sync_collection(self.collection_name)

        doc = collection.find_one({"_id": ObjectId(export_id)})
        if doc:
            doc["id"] = str(doc["_id"])
            return _doc_to_export(doc)
        return None

    def update_status(
        self,
        export_id: str,
        status: ExportStatus,
        error: Optional[str] = None,
    ) -> bool:
        """Update export status."""
        collection = get_sync_collection(self.collection_name)

        update_doc = {"status": status.value}
        if error:
            update_doc["error"] = error

        result = collection.update_one(
            {"_id": ObjectId(export_id)},
            {"$set": update_doc}
        )
        return result.modified_count > 0

    def update(self, export_id: str, update_doc: dict) -> bool:
        """Update export with arbitrary fields."""
        collection = get_sync_collection(self.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(export_id)},
            {"$set": update_doc}
        )
        return result.modified_count > 0


class _ExportData:
    """Simple export data holder."""
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


def _doc_to_export(doc: dict) -> _ExportData:
    """Convert MongoDB doc to export data object."""
    return _ExportData(
        id=doc.get("id") or str(doc.get("_id")),
        job_id=doc.get("job_id"),
        user_id=doc.get("user_id"),
        label_filter=doc.get("label_filter"),
        status=ExportStatus(doc["status"]) if doc.get("status") else ExportStatus.PENDING,
        file_path=doc.get("file_path"),
        row_count=doc.get("row_count"),
        error=doc.get("error"),
        created_at=doc.get("created_at"),
        completed_at=doc.get("completed_at"),
    )
