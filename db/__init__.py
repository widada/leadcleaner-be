"""LeadCleaner AI - Database module."""

from db.mongo import get_database, get_collection, mongo_client

__all__ = ["get_database", "get_collection", "mongo_client"]
