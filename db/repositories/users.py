"""
LeadCleaner AI - Users Repository
Database operations for users collection.
"""

import secrets
from datetime import datetime
from typing import Optional

from bson import ObjectId

from db.mongo import get_collection, get_sync_collection, Collections
from models.user import User, UserCreate


class UsersRepository:
    """Repository for users collection (async)."""

    collection_name = Collections.USERS

    @classmethod
    async def get_by_id(cls, user_id: str) -> Optional[User]:
        """Get user by user_id."""
        collection = get_collection(cls.collection_name)
        doc = await collection.find_one({"user_id": user_id})
        if doc:
            doc["_id"] = str(doc["_id"])
            return User(**doc)
        return None

    @classmethod
    async def get_by_api_key(cls, api_key: str) -> Optional[User]:
        """Get user by API key."""
        collection = get_collection(cls.collection_name)
        doc = await collection.find_one({"api_key": api_key})
        if doc:
            doc["_id"] = str(doc["_id"])
            return User(**doc)
        return None

    @classmethod
    async def get_by_email(cls, email: str) -> Optional[User]:
        """Get user by email."""
        collection = get_collection(cls.collection_name)
        doc = await collection.find_one({"email": email})
        if doc:
            doc["_id"] = str(doc["_id"])
            return User(**doc)
        return None

    @classmethod
    async def create(cls, data: UserCreate) -> User:
        """Create a new user."""
        collection = get_collection(cls.collection_name)

        # Generate API key
        api_key = secrets.token_urlsafe(32)

        doc = {
            "user_id": data.user_id,
            "email": data.email,
            "api_key": api_key,
            "plan": data.plan,
            "credits_balance": data.credits_balance,
            "credits_used_total": 0,
            "stripe_customer_id": None,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
        }

        result = await collection.insert_one(doc)
        doc["_id"] = str(result.inserted_id)
        return User(**doc)

    @classmethod
    async def deduct_credits(cls, user_id: str, amount: int) -> bool:
        """
        Atomically deduct credits from user.
        Returns True if successful, False if insufficient credits.
        """
        collection = get_collection(cls.collection_name)

        result = await collection.update_one(
            {"user_id": user_id, "credits_balance": {"$gte": amount}},
            {
                "$inc": {
                    "credits_balance": -amount,
                    "credits_used_total": amount,
                },
                "$set": {"updated_at": datetime.utcnow()},
            },
        )

        return result.modified_count > 0

    @classmethod
    async def add_credits(cls, user_id: str, amount: int) -> bool:
        """Add credits to user."""
        collection = get_collection(cls.collection_name)

        result = await collection.update_one(
            {"user_id": user_id},
            {
                "$inc": {"credits_balance": amount},
                "$set": {"updated_at": datetime.utcnow()},
            },
        )

        return result.modified_count > 0

    @classmethod
    async def update_plan(cls, user_id: str, plan: str) -> bool:
        """Update user plan."""
        collection = get_collection(cls.collection_name)

        result = await collection.update_one(
            {"user_id": user_id},
            {
                "$set": {
                    "plan": plan,
                    "updated_at": datetime.utcnow(),
                },
            },
        )

        return result.modified_count > 0


class SyncUsersRepository:
    """Repository for users collection (sync, for Celery)."""

    collection_name = Collections.USERS

    @classmethod
    def get_by_id(cls, user_id: str) -> Optional[User]:
        """Get user by user_id."""
        collection = get_sync_collection(cls.collection_name)
        doc = collection.find_one({"user_id": user_id})
        if doc:
            doc["_id"] = str(doc["_id"])
            return User(**doc)
        return None

    @classmethod
    def deduct_credits(cls, user_id: str, amount: int) -> bool:
        """Atomically deduct credits from user."""
        collection = get_sync_collection(cls.collection_name)

        result = collection.update_one(
            {"user_id": user_id, "credits_balance": {"$gte": amount}},
            {
                "$inc": {
                    "credits_balance": -amount,
                    "credits_used_total": amount,
                },
                "$set": {"updated_at": datetime.utcnow()},
            },
        )

        return result.modified_count > 0
