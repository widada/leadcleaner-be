"""
LeadCleaner AI - Web Snapshots Repository
Database operations for web_snapshots collection.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional

from bson import ObjectId

from db.mongo import get_collection, get_sync_collection, Collections
from app.config import settings


class WebSnapshotsRepository:
    """Repository for web_snapshots collection (async)."""

    collection_name = Collections.WEB_SNAPSHOTS

    @classmethod
    async def get_by_domain(cls, root_domain: str) -> Optional[Any]:
        """Get snapshot by root domain."""
        collection = get_collection(cls.collection_name)

        doc = await collection.find_one({"root_domain": root_domain})
        if doc:
            return _doc_to_snapshot(doc)
        return None

    @classmethod
    async def get_fresh(cls, root_domain: str) -> Optional[Any]:
        """Get snapshot only if it's fresh (within TTL)."""
        collection = get_collection(cls.collection_name)

        ttl_cutoff = datetime.now(timezone.utc) - timedelta(days=settings.web_snapshot_ttl_days)

        doc = await collection.find_one({
            "root_domain": root_domain,
            "fetched_at": {"$gte": ttl_cutoff},
            "error": None,  # Don't use cached errors
        })

        if doc:
            return _doc_to_snapshot(doc)
        return None

    @classmethod
    async def upsert(cls, snapshot_data: dict) -> str:
        """Upsert a web snapshot."""
        collection = get_collection(cls.collection_name)

        doc = {**snapshot_data}
        doc["updated_at"] = datetime.now(timezone.utc)

        result = await collection.update_one(
            {"root_domain": snapshot_data["root_domain"]},
            {
                "$set": doc,
                "$setOnInsert": {"created_at": datetime.now(timezone.utc)},
            },
            upsert=True,
        )

        if result.upserted_id:
            return str(result.upserted_id)

        # Get existing document ID
        existing = await collection.find_one({"root_domain": snapshot_data["root_domain"]})
        return str(existing["_id"]) if existing else ""


class WebSnapshotsRepositorySync:
    """Repository for web_snapshots collection (sync, for Celery)."""

    collection_name = Collections.WEB_SNAPSHOTS

    def __init__(self, mongo_client=None):
        self.mongo_client = mongo_client

    def get_fresh(self, root_domain: str) -> Optional[Any]:
        """Get snapshot only if it's fresh (within TTL)."""
        collection = get_sync_collection(self.collection_name)

        ttl_cutoff = datetime.now(timezone.utc) - timedelta(days=settings.web_snapshot_ttl_days)

        doc = collection.find_one({
            "root_domain": root_domain,
            "fetched_at": {"$gte": ttl_cutoff},
            "error": None,
        })

        if doc:
            return _doc_to_snapshot(doc)
        return None

    def upsert(self, snapshot_data: dict) -> str:
        """Upsert a web snapshot."""
        collection = get_sync_collection(self.collection_name)

        doc = {**snapshot_data}
        doc["updated_at"] = datetime.now(timezone.utc)

        result = collection.update_one(
            {"root_domain": snapshot_data["root_domain"]},
            {
                "$set": doc,
                "$setOnInsert": {"created_at": datetime.now(timezone.utc)},
            },
            upsert=True,
        )

        if result.upserted_id:
            return str(result.upserted_id)

        existing = collection.find_one({"root_domain": snapshot_data["root_domain"]})
        return str(existing["_id"]) if existing else ""


class _SnapshotData:
    """Simple snapshot data holder."""
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


def _doc_to_snapshot(doc: dict) -> _SnapshotData:
    """Convert MongoDB doc to snapshot data object."""
    from models.enums import CompanyRiskFlag

    # Parse flags
    flags = []
    for flag in doc.get("flags", []):
        try:
            flags.append(CompanyRiskFlag(flag))
        except ValueError:
            pass

    return _SnapshotData(
        id=str(doc["_id"]),
        root_domain=doc.get("root_domain"),
        main_page=doc.get("main_page"),
        about_page=doc.get("about_page"),
        contact_page=doc.get("contact_page"),
        careers_page=doc.get("careers_page"),
        flags=flags,
        error=doc.get("error"),
        fetched_at=doc.get("fetched_at"),
    )
