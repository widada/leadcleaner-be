"""
LeadCleaner AI - Jobs Repository
Database operations for jobs collection.
"""

from datetime import datetime, timezone
from typing import Any, Optional

from bson import ObjectId

from db.mongo import get_collection, get_sync_collection, Collections
from models.enums import JobStatus as JobStatusEnum


class JobsRepository:
    """Repository for jobs collection (async)."""

    collection_name = Collections.JOBS

    @classmethod
    async def get_by_id(cls, job_id: str, user_id: Optional[str] = None) -> Optional[Any]:
        """Get job by ID, optionally filtered by user."""
        collection = get_collection(cls.collection_name)

        query = {"_id": ObjectId(job_id)}
        if user_id:
            query["user_id"] = user_id

        doc = await collection.find_one(query)
        if doc:
            return _doc_to_job(doc)
        return None

    @classmethod
    async def create(
        cls,
        user_id: str,
        job_name: Optional[str],
        file_path: str,
        file_name: str,
        file_size: int,
    ) -> Any:
        """Create a new job."""
        collection = get_collection(cls.collection_name)

        doc = {
            "user_id": user_id,
            "job_name": job_name,
            "status": JobStatusEnum.DRAFT.value,
            "file_path": file_path,
            "file_name": file_name,
            "file_size": file_size,
            "mapping": None,
            "total_leads": 0,
            "processed_leads": 0,
            "results": None,
            "error": None,
            "created_at": datetime.now(timezone.utc),
            "started_at": None,
            "completed_at": None,
        }

        result = await collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return _doc_to_job(doc)

    @classmethod
    async def set_mapping(
        cls,
        job_id: str,
        mapping: dict,
    ) -> bool:
        """Set mapping for a job."""
        collection = get_collection(cls.collection_name)

        result = await collection.update_one(
            {"_id": ObjectId(job_id), "status": JobStatusEnum.DRAFT.value},
            {
                "$set": {
                    "mapping": mapping,
                    "status": JobStatusEnum.READY.value,
                }
            },
        )

        return result.modified_count > 0

    @classmethod
    async def set_status(
        cls,
        job_id: str,
        new_status: JobStatusEnum,
        required_status: Optional[list[JobStatusEnum]] = None,
    ) -> bool:
        """
        Atomically set job status.
        If required_status is provided, only update if current status matches.
        """
        collection = get_collection(cls.collection_name)

        query = {"_id": ObjectId(job_id)}
        if required_status:
            query["status"] = {"$in": [s.value for s in required_status]}

        update: dict[str, Any] = {
            "$set": {
                "status": new_status.value,
                "updated_at": datetime.utcnow(),
            }
        }

        # Set timestamps based on status
        if new_status == JobStatusEnum.PROCESSING:
            update["$set"]["progress.started_at"] = datetime.utcnow()
        elif new_status in [JobStatusEnum.COMPLETED, JobStatusEnum.FAILED, JobStatusEnum.CANCELED]:
            update["$set"]["progress.finished_at"] = datetime.utcnow()

        result = await collection.update_one(query, update)
        return result.modified_count > 0

    @classmethod
    async def set_total_rows(cls, job_id: str, total_rows: int) -> bool:
        """Set total rows for a job."""
        collection = get_collection(cls.collection_name)

        result = await collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$set": {
                    "progress.total_rows": total_rows,
                    "updated_at": datetime.utcnow(),
                }
            },
        )

        return result.modified_count > 0

    @classmethod
    async def set_batch_meta(cls, job_id: str, batch_count: int) -> bool:
        """Set batch metadata for a job."""
        collection = get_collection(cls.collection_name)

        result = await collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$set": {
                    "meta.batch_count": batch_count,
                    "meta.batch_done": 0,
                    "meta.batch_failed": 0,
                    "updated_at": datetime.utcnow(),
                }
            },
        )

        return result.modified_count > 0

    @classmethod
    async def set_error(cls, job_id: str, code: str, message: str, detail: Any = None) -> bool:
        """Set error for a job."""
        collection = get_collection(cls.collection_name)

        result = await collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$set": {
                    "status": JobStatusEnum.FAILED.value,
                    "error": {"code": code, "message": message, "detail": detail},
                    "progress.finished_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow(),
                }
            },
        )

        return result.modified_count > 0

    @classmethod
    async def list_by_user(
        cls,
        user_id: str,
        status: Optional[JobStatusEnum] = None,
        limit: int = 20,
        cursor: Optional[str] = None,
    ) -> tuple[list[Any], Optional[str]]:
        """List jobs for a user with pagination."""
        collection = get_collection(cls.collection_name)

        query: dict[str, Any] = {"user_id": user_id}
        if status:
            query["status"] = status.value
        if cursor:
            query["_id"] = {"$lt": ObjectId(cursor)}

        cursor_result = collection.find(query).sort("_id", -1).limit(limit + 1)
        docs = await cursor_result.to_list(length=limit + 1)

        # Determine next cursor
        next_cursor = None
        if len(docs) > limit:
            docs = docs[:limit]
            next_cursor = str(docs[-1]["_id"])

        jobs = []
        for doc in docs:
            jobs.append(_doc_to_job(doc))

        return jobs, next_cursor


class SyncJobsRepository:
    """Repository for jobs collection (sync, for Celery)."""

    collection_name = Collections.JOBS

    @classmethod
    def get_by_id(cls, job_id: str) -> Optional[Any]:
        """Get job by ID."""
        collection = get_sync_collection(cls.collection_name)

        doc = collection.find_one({"_id": ObjectId(job_id)})
        if doc:
            return _doc_to_job(doc)
        return None

    @classmethod
    def set_status(
        cls,
        job_id: str,
        new_status: JobStatusEnum,
        required_status: Optional[list[JobStatusEnum]] = None,
    ) -> bool:
        """Atomically set job status."""
        collection = get_sync_collection(cls.collection_name)

        query = {"_id": ObjectId(job_id)}
        if required_status:
            query["status"] = {"$in": [s.value for s in required_status]}

        update: dict[str, Any] = {
            "$set": {
                "status": new_status.value,
                "updated_at": datetime.now(timezone.utc),
            }
        }

        if new_status == JobStatusEnum.RUNNING:
            update["$set"]["started_at"] = datetime.now(timezone.utc)
        elif new_status in [JobStatusEnum.COMPLETED, JobStatusEnum.FAILED, JobStatusEnum.CANCELLED]:
            update["$set"]["completed_at"] = datetime.now(timezone.utc)

        result = collection.update_one(query, update)
        return result.modified_count > 0

    @classmethod
    def set_total_rows(cls, job_id: str, total_rows: int) -> bool:
        """Set total rows for a job."""
        collection = get_sync_collection(cls.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$set": {
                    "progress.total_rows": total_rows,
                    "updated_at": datetime.utcnow(),
                }
            },
        )

        return result.modified_count > 0

    @classmethod
    def set_batch_meta(cls, job_id: str, batch_count: int) -> bool:
        """Set batch metadata for a job."""
        collection = get_sync_collection(cls.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$set": {
                    "meta.batch_count": batch_count,
                    "meta.batch_done": 0,
                    "meta.batch_failed": 0,
                    "updated_at": datetime.utcnow(),
                }
            },
        )

        return result.modified_count > 0

    @classmethod
    def inc_progress(
        cls,
        job_id: str,
        processed: int = 0,
        good: int = 0,
        risky: int = 0,
        trash: int = 0,
        credits: int = 0,
        nb_calls: int = 0,
        ai_calls: int = 0,
        web_fetch: int = 0,
    ) -> bool:
        """Increment progress counters."""
        collection = get_sync_collection(cls.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$inc": {
                    "progress.processed_rows": processed,
                    "progress.good_count": good,
                    "progress.risky_count": risky,
                    "progress.trash_count": trash,
                    "cost.credits_charged": credits,
                    "cost.neverbounce_calls": nb_calls,
                    "cost.openai_calls": ai_calls,
                    "cost.web_fetch_count": web_fetch,
                },
                "$set": {"updated_at": datetime.utcnow()},
            },
        )

        return result.modified_count > 0

    @classmethod
    def inc_batch_done(cls, job_id: str) -> bool:
        """Increment batch done counter."""
        collection = get_sync_collection(cls.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$inc": {"meta.batch_done": 1},
                "$set": {"updated_at": datetime.utcnow()},
            },
        )

        return result.modified_count > 0

    @classmethod
    def inc_batch_failed(cls, job_id: str) -> bool:
        """Increment batch failed counter."""
        collection = get_sync_collection(cls.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$inc": {"meta.batch_failed": 1},
                "$set": {"updated_at": datetime.utcnow()},
            },
        )

        return result.modified_count > 0

    @classmethod
    def set_error(cls, job_id: str, code: str, message: str, detail: Any = None) -> bool:
        """Set error for a job."""
        collection = get_sync_collection(cls.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$set": {
                    "status": JobStatusEnum.FAILED.value,
                    "error": {"code": code, "message": message, "detail": detail},
                    "progress.finished_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )

        return result.modified_count > 0


class JobsRepositorySync:
    """Sync repository for jobs (Celery workers)."""

    collection_name = Collections.JOBS

    def __init__(self, mongo_client=None):
        self.mongo_client = mongo_client

    def get_by_id(self, job_id: str) -> Optional[Any]:
        """Get job by ID."""
        collection = get_sync_collection(self.collection_name)

        doc = collection.find_one({"_id": ObjectId(job_id)})
        if doc:
            return _doc_to_job(doc)
        return None

    def update_status(
        self,
        job_id: str,
        status: JobStatusEnum,
        error: Optional[str] = None,
    ) -> bool:
        """Update job status."""
        collection = get_sync_collection(self.collection_name)

        update_doc: dict[str, Any] = {
            "status": status.value,
            "updated_at": datetime.now(timezone.utc),
        }

        if error:
            update_doc["error"] = error

        if status == JobStatusEnum.COMPLETED:
            update_doc["completed_at"] = datetime.now(timezone.utc)

        result = collection.update_one(
            {"_id": ObjectId(job_id)},
            {"$set": update_doc}
        )
        return result.modified_count > 0

    def update(self, job_id: str, update_doc: dict) -> bool:
        """Update job with arbitrary fields."""
        collection = get_sync_collection(self.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(job_id)},
            {"$set": update_doc}
        )
        return result.modified_count > 0

    def increment_processed(self, job_id: str, count: int) -> bool:
        """Increment processed leads count."""
        collection = get_sync_collection(self.collection_name)

        result = collection.update_one(
            {"_id": ObjectId(job_id)},
            {
                "$inc": {"processed_leads": count},
                "$set": {"updated_at": datetime.now(timezone.utc)},
            }
        )
        return result.modified_count > 0


class _JobData:
    """Simple job data holder."""
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


def _doc_to_job(doc: dict) -> _JobData:
    """Convert MongoDB doc to job data object."""
    return _JobData(
        id=str(doc["_id"]),
        user_id=doc.get("user_id"),
        job_name=doc.get("job_name"),
        status=JobStatusEnum(doc["status"]) if doc.get("status") else JobStatusEnum.DRAFT,
        file_path=doc.get("file_path"),
        file_name=doc.get("file_name"),
        mapping=doc.get("mapping"),
        total_leads=doc.get("total_leads", 0),
        processed_leads=doc.get("processed_leads", 0),
        results=doc.get("results"),
        error=doc.get("error"),
        created_at=doc.get("created_at"),
        started_at=doc.get("started_at"),
        completed_at=doc.get("completed_at"),
    )
