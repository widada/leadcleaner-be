"""
LeadCleaner AI - Users Router
User management and profile endpoints.
"""

from fastapi import APIRouter, Depends

from app.dependencies import get_current_user
from db.repositories.users import UsersRepository
from models.user import User, UserResponse, UserCreate

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Get current user profile."""
    return UserResponse(
        user_id=current_user.user_id,
        email=current_user.email,
        plan=current_user.plan,
        credits_balance=current_user.credits_balance,
        created_at=current_user.created_at,
    )


# Admin endpoint for creating users (should be protected in production)
@router.post("/", response_model=UserResponse, status_code=201)
async def create_user(data: UserCreate):
    """
    Create a new user.
    Note: In production, this should be protected or removed.
    """
    user = await UsersRepository.create(data)
    return UserResponse(
        user_id=user.user_id,
        email=user.email,
        plan=user.plan,
        credits_balance=user.credits_balance,
        created_at=user.created_at,
    )
