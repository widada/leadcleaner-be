"""
LeadCleaner AI - Lead Model (MongoDB document)
Pydantic models for lead storage.
"""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from models.enums import (
    BusinessType,
    CompanyRiskFlag,
    Department,
    EmailPrecheckStatus,
    LeadLabel,
    NeverBounceStatus,
    Seniority,
    SizeRange,
    YesNoUnknown,
)


# =============================================================================
# Lead Sub-models (for storage)
# =============================================================================


class LeadInputDoc(BaseModel):
    """Input data stored in lead document."""

    email: Optional[str] = None
    name: Optional[str] = None
    company: Optional[str] = None
    website: Optional[str] = None
    job_title: Optional[str] = None
    raw_row: Optional[dict[str, Any]] = None


class LeadDerivedDoc(BaseModel):
    """Derived data stored in lead document."""

    email_domain: Optional[str] = None
    root_domain: Optional[str] = None
    website_final: Optional[str] = None


class LeadPrecheckDoc(BaseModel):
    """Precheck result stored in lead document."""

    status: EmailPrecheckStatus
    is_role_email: bool = False
    is_disposable: bool = False
    mx_ok: Optional[bool] = None
    reasons: list[str] = Field(default_factory=list)


class LeadNeverBounceDoc(BaseModel):
    """NeverBounce result stored in lead document."""

    status: Optional[NeverBounceStatus] = None
    raw: Optional[dict[str, Any]] = None
    checked_at: Optional[datetime] = None


class LeadWebDoc(BaseModel):
    """Web snapshot reference stored in lead document."""

    snapshot_id: Optional[str] = None
    flags: list[CompanyRiskFlag] = Field(default_factory=list)
    fetched_at: Optional[datetime] = None


class LeadDecisionMakerDoc(BaseModel):
    """Decision maker AI result stored in lead document."""

    status: Optional[YesNoUnknown] = None
    seniority: Optional[Seniority] = None
    department: Optional[Department] = None
    confidence: Optional[float] = None
    reason: Optional[str] = None


class LeadCompanyRealDoc(BaseModel):
    """Company reality AI result stored in lead document."""

    status: Optional[YesNoUnknown] = None
    risk_flags: list[CompanyRiskFlag] = Field(default_factory=list)
    confidence: Optional[float] = None
    reason: Optional[str] = None


class LeadEnrichmentDoc(BaseModel):
    """Enrichment AI result stored in lead document."""

    industry: Optional[str] = None
    size_range: Optional[SizeRange] = None
    business_type: Optional[BusinessType] = None
    confidence: Optional[float] = None


class LeadAIDoc(BaseModel):
    """All AI results stored in lead document."""

    decision_maker: Optional[LeadDecisionMakerDoc] = None
    company_real: Optional[LeadCompanyRealDoc] = None
    enrichment: Optional[LeadEnrichmentDoc] = None


class LeadScoringBreakdownDoc(BaseModel):
    """Score breakdown stored in lead document."""

    deliverability: float = 0.0
    decision_maker: float = 0.0
    company_real: float = 0.0
    enrichment: float = 0.0
    penalty: float = 0.0


class LeadScoringDoc(BaseModel):
    """Scoring result stored in lead document."""

    score: float
    label: LeadLabel
    breakdown: LeadScoringBreakdownDoc
    reasons: list[str] = Field(default_factory=list)


class LeadProcessingDoc(BaseModel):
    """Processing state stored in lead document."""

    step: Optional[str] = None
    is_final: bool = False
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Main Lead Document Model
# =============================================================================


class Lead(BaseModel):
    """Lead document model for MongoDB."""

    id: Optional[str] = Field(default=None, alias="_id")
    job_id: str
    user_id: str

    input: LeadInputDoc
    derived: LeadDerivedDoc = Field(default_factory=LeadDerivedDoc)

    precheck: Optional[LeadPrecheckDoc] = None
    neverbounce: Optional[LeadNeverBounceDoc] = None
    web: Optional[LeadWebDoc] = None
    ai: Optional[LeadAIDoc] = None
    scoring: Optional[LeadScoringDoc] = None

    processing: LeadProcessingDoc = Field(default_factory=LeadProcessingDoc)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True


# =============================================================================
# API Response Schemas
# =============================================================================


class LeadListItem(BaseModel):
    """Lead item for list response."""

    lead_id: str
    email: Optional[str]
    name: Optional[str]
    company: Optional[str]
    job_title: Optional[str]
    email_status: Optional[str]  # Combined precheck + NB
    decision_maker: Optional[dict]
    company_real: Optional[dict]
    enrichment: Optional[dict]
    score: float
    label: LeadLabel


class LeadListResponse(BaseModel):
    """Response for lead list."""

    items: list[LeadListItem]
    next_cursor: Optional[str] = None


class LeadDetailResponse(BaseModel):
    """Detailed lead information."""

    lead_id: str
    input: LeadInputDoc
    derived: LeadDerivedDoc
    precheck: Optional[LeadPrecheckDoc]
    neverbounce: Optional[LeadNeverBounceDoc]
    web: Optional[LeadWebDoc]
    ai: Optional[LeadAIDoc]
    scoring: Optional[LeadScoringDoc]
