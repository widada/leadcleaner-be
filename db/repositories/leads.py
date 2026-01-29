"""
LeadCleaner AI - Leads Repository
Database operations for leads collection.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pymongo import UpdateOne

from db.mongo import get_collection, get_sync_collection, Collections
from models.enums import LeadLabel
from models.lead_types import LeadWorkItem


class LeadsRepository:
    """Repository for leads collection (async)."""

    collection_name = Collections.LEADS

    @classmethod
    async def get_by_id(cls, lead_id: str, job_id: Optional[str] = None) -> Optional[LeadWorkItem]:
        """Get lead by ID."""
        collection = get_collection(cls.collection_name)

        query = {"_id": ObjectId(lead_id)}
        if job_id:
            query["job_id"] = job_id

        doc = await collection.find_one(query)
        if doc:
            return cls._doc_to_lead(doc)
        return None

    @classmethod
    async def list_by_job(
        cls,
        job_id: str,
        label: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "score_desc",
        limit: int = 50,
        cursor: Optional[str] = None,
    ) -> tuple[List[LeadWorkItem], Optional[str]]:
        """List leads for a job with filtering and pagination."""
        collection = get_collection(cls.collection_name)

        query: dict[str, Any] = {"job_id": job_id}

        # Filter by label
        if label and label != "ALL":
            query["label"] = label

        # Search (simple substring match)
        if search:
            query["$or"] = [
                {"input.email": {"$regex": search, "$options": "i"}},
                {"input.company": {"$regex": search, "$options": "i"}},
                {"input.first_name": {"$regex": search, "$options": "i"}},
                {"input.last_name": {"$regex": search, "$options": "i"}},
            ]

        # Sorting
        if sort_by == "score_desc":
            sort = [("derived.scoring_result.total_score", -1), ("_id", 1)]
        elif sort_by == "score_asc":
            sort = [("derived.scoring_result.total_score", 1), ("_id", 1)]
        else:
            sort = [("row_index", 1)]

        # Cursor-based pagination
        if cursor:
            query["_id"] = {"$gt": ObjectId(cursor)}

        cursor_result = collection.find(query).sort(sort).limit(limit + 1)
        docs = await cursor_result.to_list(length=limit + 1)

        # Determine next cursor
        next_cursor = None
        if len(docs) > limit:
            docs = docs[:limit]
            next_cursor = str(docs[-1]["_id"])

        leads = []
        for doc in docs:
            leads.append(cls._doc_to_lead(doc))

        return leads, next_cursor

    @classmethod
    async def count_by_job(cls, job_id: str, label: Optional[str] = None) -> int:
        """Count leads for a job."""
        collection = get_collection(cls.collection_name)

        query: dict[str, Any] = {"job_id": job_id}
        if label and label != "ALL":
            query["label"] = label

        return await collection.count_documents(query)

    @classmethod
    async def get_by_job_id_paginated(
        cls,
        job_id: str,
        label: Optional[LeadLabel] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> List[LeadWorkItem]:
        """Get leads for a job with pagination."""
        collection = get_collection(cls.collection_name)

        query: dict[str, Any] = {"job_id": job_id}
        if label:
            query["label"] = label.value

        cursor = collection.find(query).skip(skip).limit(limit).sort("row_index", 1)
        docs = await cursor.to_list(length=limit)

        leads = []
        for doc in docs:
            leads.append(cls._doc_to_lead(doc))
        return leads

    @classmethod
    async def count_by_job_id(
        cls,
        job_id: str,
        label: Optional[LeadLabel] = None,
    ) -> int:
        """Count leads for a job with optional label filter."""
        collection = get_collection(cls.collection_name)

        query: dict[str, Any] = {"job_id": job_id}
        if label:
            query["label"] = label.value

        return await collection.count_documents(query)

    @classmethod
    async def count_by_label(cls, job_id: str) -> Dict[str, int]:
        """Count leads by label for a job."""
        collection = get_collection(cls.collection_name)

        pipeline = [
            {"$match": {"job_id": job_id}},
            {"$group": {"_id": "$label", "count": {"$sum": 1}}},
        ]

        cursor = collection.aggregate(pipeline)
        results = await cursor.to_list(length=10)

        counts = {}
        for item in results:
            if item["_id"]:
                counts[item["_id"]] = item["count"]

        return counts

    @classmethod
    async def get_score_stats(cls, job_id: str) -> Dict[str, Any]:
        """Get score statistics for a job."""
        collection = get_collection(cls.collection_name)

        pipeline = [
            {"$match": {"job_id": job_id, "derived.scoring_result.total_score": {"$exists": True}}},
            {
                "$group": {
                    "_id": None,
                    "avg_score": {"$avg": "$derived.scoring_result.total_score"},
                    "min_score": {"$min": "$derived.scoring_result.total_score"},
                    "max_score": {"$max": "$derived.scoring_result.total_score"},
                }
            },
        ]

        cursor = collection.aggregate(pipeline)
        results = await cursor.to_list(length=1)

        if results:
            return {
                "avg_score": round(results[0].get("avg_score", 0), 2),
                "min_score": results[0].get("min_score", 0),
                "max_score": results[0].get("max_score", 0),
            }
        return {"avg_score": 0, "min_score": 0, "max_score": 0}

    @classmethod
    def _doc_to_lead(cls, doc: dict) -> LeadWorkItem:
        """Convert MongoDB document to LeadWorkItem."""
        from models.lead_types import LeadInput, LeadDerived

        lead_data = {
            "id": str(doc["_id"]),
            "job_id": doc.get("job_id"),
            "user_id": doc.get("user_id"),
            "row_index": doc.get("row_index", 0),
            "input": LeadInput(**doc.get("input", {})) if doc.get("input") else LeadInput(email=""),
            "label": LeadLabel(doc["label"]) if doc.get("label") else None,
        }

        # Parse derived data if present
        derived_data = doc.get("derived")
        if derived_data:
            lead_data["derived"] = LeadDerived(**derived_data)

        return LeadWorkItem(**lead_data)


class SyncLeadsRepository:
    """Repository for leads collection (sync, for Celery)."""

    collection_name = Collections.LEADS

    @classmethod
    def bulk_upsert(cls, job_id: str, user_id: str, leads: list[LeadWorkItem]) -> dict:
        """
        Bulk upsert leads. Uses (job_id, input.email) as unique key.
        Returns counts of inserted/updated.
        """
        collection = get_sync_collection(cls.collection_name)

        if not leads:
            return {"inserted": 0, "updated": 0}

        operations = []
        for lead in leads:
            doc = cls._lead_to_doc(job_id, user_id, lead)
            operations.append(
                UpdateOne(
                    {"job_id": job_id, "input.email": lead.input.email},
                    {"$set": doc, "$setOnInsert": {"created_at": datetime.utcnow()}},
                    upsert=True,
                )
            )

        result = collection.bulk_write(operations, ordered=False)
        return {
            "inserted": result.upserted_count,
            "updated": result.modified_count,
        }

    @classmethod
    def _lead_to_doc(cls, job_id: str, user_id: str, lead: LeadWorkItem) -> dict:
        """Convert LeadWorkItem to MongoDB document."""
        doc = {
            "job_id": job_id,
            "user_id": user_id,
            "input": lead.input.model_dump() if lead.input else {},
            "derived": lead.derived.model_dump() if lead.derived else {},
            "precheck": lead.precheck.model_dump() if lead.precheck else None,
            "neverbounce": lead.neverbounce.model_dump() if lead.neverbounce else None,
            "web": lead.web.model_dump() if lead.web else None,
            "ai": None,
            "scoring": lead.scoring.model_dump() if lead.scoring else None,
            "processing": {
                "step": "completed" if lead.is_final else "processing",
                "is_final": lead.is_final,
                "updated_at": datetime.utcnow(),
            },
            "updated_at": datetime.utcnow(),
        }

        # Handle AI results
        if lead.ai:
            doc["ai"] = {
                "decision_maker": lead.ai.decision_maker.model_dump() if lead.ai.decision_maker else None,
                "company_real": lead.ai.company_real.model_dump() if lead.ai.company_real else None,
                "enrichment": lead.ai.enrichment.model_dump() if lead.ai.enrichment else None,
            }

        return doc

    @classmethod
    def find_stream(
        cls,
        job_id: str,
        label: Optional[str] = None,
        selected_ids: Optional[list[str]] = None,
        batch_size: int = 2000,
    ):
        """Stream leads for export."""
        collection = get_sync_collection(cls.collection_name)

        query: dict[str, Any] = {"job_id": job_id}

        if selected_ids:
            query["_id"] = {"$in": [ObjectId(id) for id in selected_ids]}
        elif label and label != "ALL":
            query["label"] = label

        return collection.find(query).batch_size(batch_size)


class LeadsRepositorySync:
    """Sync repository for leads (Celery workers)."""

    collection_name = Collections.LEADS

    def __init__(self, mongo_client=None):
        self.mongo_client = mongo_client

    def create(self, lead: LeadWorkItem) -> Optional[str]:
        """
        Create a new lead document.
        Returns lead ID or None if duplicate.
        """
        collection = get_sync_collection(self.collection_name)

        doc = {
            "job_id": lead.job_id,
            "user_id": lead.user_id,
            "row_index": lead.row_index,
            "input": lead.input.model_dump() if lead.input else {},
            "derived": lead.derived.model_dump() if lead.derived else {},
            "label": lead.label.value if lead.label else None,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }

        try:
            result = collection.insert_one(doc)
            return str(result.inserted_id)
        except Exception as e:
            # Likely duplicate key error
            if "duplicate key" in str(e).lower():
                return None
            raise

    def get_by_id(self, lead_id: str) -> Optional[LeadWorkItem]:
        """Get lead by ID."""
        collection = get_sync_collection(self.collection_name)

        doc = collection.find_one({"_id": ObjectId(lead_id)})
        if doc:
            return self._doc_to_lead(doc)
        return None

    def update(self, lead_id: str, lead: LeadWorkItem) -> bool:
        """Update a lead document."""
        collection = get_sync_collection(self.collection_name)

        update_doc = {
            "derived": lead.derived.model_dump() if lead.derived else {},
            "label": lead.label.value if lead.label else None,
            "updated_at": datetime.now(timezone.utc),
        }

        result = collection.update_one(
            {"_id": ObjectId(lead_id)},
            {"$set": update_doc}
        )
        return result.modified_count > 0

    def get_by_job_id(
        self,
        job_id: str,
        label: Optional[LeadLabel] = None,
    ) -> List[LeadWorkItem]:
        """Get all leads for a job."""
        collection = get_sync_collection(self.collection_name)

        query: dict[str, Any] = {"job_id": job_id}
        if label:
            query["label"] = label.value

        docs = list(collection.find(query).sort("row_index", 1))
        return [self._doc_to_lead(doc) for doc in docs]

    def count_by_label(self, job_id: str) -> Dict[str, int]:
        """Count leads by label for a job."""
        collection = get_sync_collection(self.collection_name)

        pipeline = [
            {"$match": {"job_id": job_id}},
            {"$group": {"_id": "$label", "count": {"$sum": 1}}},
        ]

        results = list(collection.aggregate(pipeline))

        counts = {}
        for item in results:
            if item["_id"]:
                counts[item["_id"]] = item["count"]

        return counts

    def _doc_to_lead(self, doc: dict) -> LeadWorkItem:
        """Convert MongoDB document to LeadWorkItem."""
        from models.lead_types import LeadInput, LeadDerived

        lead_data = {
            "id": str(doc["_id"]),
            "job_id": doc.get("job_id"),
            "user_id": doc.get("user_id"),
            "row_index": doc.get("row_index", 0),
            "input": LeadInput(**doc.get("input", {})) if doc.get("input") else LeadInput(email=""),
            "label": LeadLabel(doc["label"]) if doc.get("label") else None,
        }

        # Parse derived data if present
        derived_data = doc.get("derived")
        if derived_data:
            lead_data["derived"] = LeadDerived(**derived_data)

        return LeadWorkItem(**lead_data)
