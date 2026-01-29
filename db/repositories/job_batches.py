"""
LeadCleaner AI - Job Batches Repository
Database operations for job_batches collection (idempotency tracking).
"""

from datetime import datetime, timezone
from typing import List, Optional

from bson import ObjectId

from db.mongo import get_sync_collection, Collections
from models.enums import BatchStatus


class JobBatchesRepository:
    """Repository for job_batches collection (sync, for Celery)."""

    collection_name = Collections.JOB_BATCHES

    @classmethod
    def try_start(
        cls,
        job_id: str,
        batch_no: int,
        start_row: int,
        end_row: int,
    ) -> bool:
        """
        Try to start a batch. Returns True if batch was created/started,
        False if batch is already processing/done (idempotency guard).
        """
        collection = get_sync_collection(cls.collection_name)

        # Try to insert new batch record
        try:
            collection.insert_one({
                "job_id": job_id,
                "batch_no": batch_no,
                "start_row": start_row,
                "end_row": end_row,
                "status": BatchStatus.PROCESSING.value,
                "lead_ids": [],
                "processed": 0,
                "failed": 0,
                "error": None,
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
            })
            return True
        except Exception:
            # Duplicate key - batch already exists
            pass

        # Check if existing batch can be retried
        doc = collection.find_one({"job_id": job_id, "batch_no": batch_no})
        if not doc:
            return False

        # Only retry if batch is in queued or failed status
        if doc["status"] in [BatchStatus.PENDING.value, BatchStatus.FAILED.value]:
            result = collection.update_one(
                {
                    "job_id": job_id,
                    "batch_no": batch_no,
                    "status": {"$in": [BatchStatus.PENDING.value, BatchStatus.FAILED.value]},
                },
                {
                    "$set": {
                        "status": BatchStatus.PROCESSING.value,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            return result.modified_count > 0

        # Batch is processing or done - skip
        return False

    @classmethod
    def mark_done(
        cls,
        job_id: str,
        batch_no: int,
        counts: dict,
        cost: dict,
    ) -> bool:
        """Mark a batch as done with results."""
        collection = get_sync_collection(cls.collection_name)

        result = collection.update_one(
            {"job_id": job_id, "batch_no": batch_no},
            {
                "$set": {
                    "status": BatchStatus.COMPLETED.value,
                    "counts": counts,
                    "cost": cost,
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )

        return result.modified_count > 0

    @classmethod
    def mark_failed(
        cls,
        job_id: str,
        batch_no: int,
        error_message: str,
        error_detail: Optional[str] = None,
    ) -> bool:
        """Mark a batch as failed."""
        collection = get_sync_collection(cls.collection_name)

        result = collection.update_one(
            {"job_id": job_id, "batch_no": batch_no},
            {
                "$set": {
                    "status": BatchStatus.FAILED.value,
                    "error": {"message": error_message, "detail": error_detail},
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )

        return result.modified_count > 0

    @classmethod
    def get_batch(cls, job_id: str, batch_no: int) -> Optional[dict]:
        """Get a batch by job_id and batch_no."""
        collection = get_sync_collection(cls.collection_name)

        doc = collection.find_one({"job_id": job_id, "batch_no": batch_no})
        if doc:
            doc["_id"] = str(doc["_id"])
            return doc
        return None

    @classmethod
    def get_summary(cls, job_id: str) -> dict:
        """Get summary of all batches for a job."""
        collection = get_sync_collection(cls.collection_name)

        pipeline = [
            {"$match": {"job_id": job_id}},
            {
                "$group": {
                    "_id": "$status",
                    "count": {"$sum": 1},
                }
            },
        ]

        result = list(collection.aggregate(pipeline))
        return {item["_id"]: item["count"] for item in result}


class JobBatchesRepositorySync:
    """Sync repository for job batches (Celery workers)."""

    collection_name = Collections.JOB_BATCHES

    def __init__(self, mongo_client=None):
        self.mongo_client = mongo_client

    def create(
        self,
        job_id: str,
        batch_number: int,
        lead_ids: List[str],
    ) -> str:
        """Create a new batch record."""
        collection = get_sync_collection(self.collection_name)

        doc = {
            "job_id": job_id,
            "batch_number": batch_number,
            "lead_ids": lead_ids,
            "status": BatchStatus.PENDING.value,
            "processed": 0,
            "failed": 0,
            "error": None,
            "started_at": None,
            "completed_at": None,
            "created_at": datetime.now(timezone.utc),
        }

        result = collection.insert_one(doc)
        return str(result.inserted_id)

    def try_start(self, batch_id: str) -> bool:
        """
        Try to start a batch (idempotency guard).
        Returns True if batch was started, False if already processing.
        """
        collection = get_sync_collection(self.collection_name)

        result = collection.update_one(
            {
                "_id": ObjectId(batch_id),
                "status": BatchStatus.PENDING.value,
            },
            {
                "$set": {
                    "status": BatchStatus.PROCESSING.value,
                    "started_at": datetime.now(timezone.utc),
                }
            },
        )
        return result.modified_count > 0

    def mark_completed(
        self,
        batch_id: str,
        processed: int,
        failed: int,
    ) -> bool:
        """Mark a batch as completed."""
        collection = get_sync_collection(self.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(batch_id)},
            {
                "$set": {
                    "status": BatchStatus.COMPLETED.value,
                    "processed": processed,
                    "failed": failed,
                    "completed_at": datetime.now(timezone.utc),
                }
            },
        )
        return result.modified_count > 0

    def mark_failed(self, batch_id: str, error: str) -> bool:
        """Mark a batch as failed."""
        collection = get_sync_collection(self.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(batch_id)},
            {
                "$set": {
                    "status": BatchStatus.FAILED.value,
                    "error": error,
                    "completed_at": datetime.now(timezone.utc),
                }
            },
        )
        return result.modified_count > 0
