"""
LeadCleaner AI - Web Snapshot Model
Pydantic models for web snapshot storage.
"""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from models.enums import CompanyRiskFlag


class PageSnapshotDoc(BaseModel):
    """Single page snapshot for storage."""

    url: Optional[str] = None
    status: Optional[int] = None
    title: Optional[str] = None
    meta: Optional[str] = None
    h1: Optional[str] = None
    text: Optional[str] = Field(default=None, max_length=3500)


class WebSnapshotSignals(BaseModel):
    """Extracted signals from web snapshot."""

    language: Optional[str] = None
    has_address: Optional[bool] = None
    has_phone: Optional[bool] = None
    has_contact_email: Optional[bool] = None


class WebSnapshot(BaseModel):
    """Web snapshot document model for MongoDB."""

    id: Optional[str] = Field(default=None, alias="_id")
    root_domain: str

    fetched_at: datetime = Field(default_factory=datetime.utcnow)
    final_url: Optional[str] = None
    http_status: Optional[int] = None
    error: Optional[str] = None

    pages: dict[str, PageSnapshotDoc] = Field(default_factory=dict)

    flags: list[CompanyRiskFlag] = Field(default_factory=list)
    signals: WebSnapshotSignals = Field(default_factory=WebSnapshotSignals)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
