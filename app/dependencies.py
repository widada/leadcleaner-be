"""
LeadCleaner AI - Dependencies
FastAPI dependency injection.
"""

from typing import Optional

from fastapi import Depends, Header, HTTPException, status

from app.config import settings
from app.exceptions import InvalidAPIKeyError
from db.repositories.users import UsersRepository
from models.user import User


async def get_api_key(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> str:
    """Extract API key from header."""
    if not x_api_key:
        raise InvalidAPIKeyError()
    return x_api_key


async def get_current_user(
    api_key: str = Depends(get_api_key),
) -> User:
    """Get current user from API key."""
    user = await UsersRepository.get_by_api_key(api_key)
    if not user:
        raise InvalidAPIKeyError()
    return user


async def get_current_user_optional(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> Optional[User]:
    """Get current user if API key provided (optional auth)."""
    if not x_api_key:
        return None

    user = await UsersRepository.get_by_api_key(x_api_key)
    return user
