"""
LeadCleaner AI - MongoDB Client
Async MongoDB connection using Motor.
"""

from functools import lru_cache
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase, AsyncIOMotorCollection
from pymongo import MongoClient
from pymongo.database import Database
from pymongo.collection import Collection

from app.config import settings


# =============================================================================
# Async Client (for FastAPI)
# =============================================================================


class MongoDBClient:
    """Async MongoDB client wrapper."""

    client: Optional[AsyncIOMotorClient] = None
    database: Optional[AsyncIOMotorDatabase] = None

    @classmethod
    def connect(cls) -> None:
        """Connect to MongoDB."""
        cls.client = AsyncIOMotorClient(settings.mongo_uri)
        cls.database = cls.client[settings.mongo_db]

    @classmethod
    def close(cls) -> None:
        """Close MongoDB connection."""
        if cls.client:
            cls.client.close()

    @classmethod
    def get_database(cls) -> AsyncIOMotorDatabase:
        """Get database instance."""
        if cls.database is None:
            cls.connect()
        return cls.database

    @classmethod
    def get_collection(cls, name: str) -> AsyncIOMotorCollection:
        """Get collection by name."""
        return cls.get_database()[name]


# Convenience functions
def get_database() -> AsyncIOMotorDatabase:
    """Get async database instance."""
    return MongoDBClient.get_database()


def get_collection(name: str) -> AsyncIOMotorCollection:
    """Get async collection by name."""
    return MongoDBClient.get_collection(name)


# Global reference
mongo_client = MongoDBClient


# =============================================================================
# Sync Client (for Celery workers)
# =============================================================================


class SyncMongoClient:
    """Sync MongoDB client for Celery workers."""

    _client: Optional[MongoClient] = None
    _database: Optional[Database] = None

    @classmethod
    def connect(cls) -> None:
        """Connect to MongoDB."""
        cls._client = MongoClient(settings.mongo_uri)
        cls._database = cls._client[settings.mongo_db]

    @classmethod
    def close(cls) -> None:
        """Close MongoDB connection."""
        if cls._client:
            cls._client.close()

    @classmethod
    def get_database(cls) -> Database:
        """Get sync database instance."""
        if cls._database is None:
            cls.connect()
        return cls._database

    @classmethod
    def get_collection(cls, name: str) -> Collection:
        """Get sync collection by name."""
        return cls.get_database()[name]


def get_sync_database() -> Database:
    """Get sync database instance."""
    return SyncMongoClient.get_database()


def get_sync_collection(name: str) -> Collection:
    """Get sync collection by name."""
    return SyncMongoClient.get_collection(name)


# =============================================================================
# Collection Names
# =============================================================================


class Collections:
    """Collection name constants."""

    USERS = "users"
    JOBS = "jobs"
    JOB_BATCHES = "job_batches"
    LEADS = "leads"
    WEB_SNAPSHOTS = "web_snapshots"
    EXPORTS = "exports"
    USAGE_LOGS = "usage_logs"


# =============================================================================
# Index Creation
# =============================================================================


async def create_indexes() -> None:
    """Create all required indexes."""
    db = get_database()

    # Users indexes
    users = db[Collections.USERS]
    await users.create_index("user_id", unique=True)
    await users.create_index("api_key", unique=True)
    await users.create_index("email", unique=True)

    # Jobs indexes
    jobs = db[Collections.JOBS]
    await jobs.create_index([("user_id", 1), ("created_at", -1)])
    await jobs.create_index([("user_id", 1), ("status", 1)])

    # Job batches indexes
    job_batches = db[Collections.JOB_BATCHES]
    await job_batches.create_index([("job_id", 1), ("batch_no", 1)], unique=True)

    # Leads indexes
    leads = db[Collections.LEADS]
    await leads.create_index([("job_id", 1), ("input.email", 1)], unique=True)
    await leads.create_index([("job_id", 1), ("scoring.label", 1), ("_id", 1)])
    await leads.create_index([("job_id", 1), ("scoring.score", -1), ("_id", 1)])

    # Web snapshots indexes
    web_snapshots = db[Collections.WEB_SNAPSHOTS]
    await web_snapshots.create_index("root_domain", unique=True)
    await web_snapshots.create_index("fetched_at")

    # Exports indexes
    exports = db[Collections.EXPORTS]
    await exports.create_index([("user_id", 1), ("created_at", -1)])
    await exports.create_index([("job_id", 1), ("created_at", -1)])
