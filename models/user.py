"""
LeadCleaner AI - User Model
Pydantic models for user data.
"""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field


class User(BaseModel):
    """User document model."""

    id: Optional[str] = Field(default=None, alias="_id")
    user_id: str = Field(..., description="Unique user identifier")
    email: EmailStr
    api_key: str = Field(..., description="API key for authentication")

    plan: Literal["free", "starter", "growth", "pro"] = "free"
    credits_balance: int = Field(default=0, ge=0)
    credits_used_total: int = Field(default=0, ge=0)

    stripe_customer_id: Optional[str] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True


class UserCreate(BaseModel):
    """Schema for creating a new user."""

    user_id: str
    email: EmailStr
    plan: Literal["free", "starter", "growth", "pro"] = "free"
    credits_balance: int = Field(default=100, ge=0)


class UserResponse(BaseModel):
    """Schema for user API response."""

    user_id: str
    email: str
    plan: str
    credits_balance: int
    created_at: datetime
