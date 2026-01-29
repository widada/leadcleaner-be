"""
LeadCleaner AI - Results Router
API endpoints for accessing job results.
"""

from typing import Optional, List
from fastapi import APIRouter, Depends, Query, HTTPException

from app.dependencies import get_current_user
from db.repositories.leads import LeadsRepository
from db.repositories.jobs import JobsRepository
from models.enums import LeadLabel
from models.user import UserInDB


router = APIRouter(prefix="/api/results", tags=["results"])


@router.get("/{job_id}/leads")
async def get_job_leads(
    job_id: str,
    label: Optional[str] = Query(None, description="Filter by label: GOOD, RISKY, TRASH"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=500, description="Items per page"),
    current_user: UserInDB = Depends(get_current_user),
    jobs_repo: JobsRepository = Depends(JobsRepository),
    leads_repo: LeadsRepository = Depends(LeadsRepository),
):
    """
    Get leads for a job with optional label filter and pagination.

    Returns paginated list of leads with all enrichment data.
    """
    # Verify job ownership
    job = await jobs_repo.get_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Parse label filter
    label_enum = None
    if label:
        try:
            label_enum = LeadLabel(label.upper())
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid label. Must be one of: GOOD, RISKY, TRASH"
            )

    # Get leads with pagination
    skip = (page - 1) * page_size
    leads = await leads_repo.get_by_job_id_paginated(
        job_id=job_id,
        label=label_enum,
        skip=skip,
        limit=page_size,
    )

    # Get total count
    total = await leads_repo.count_by_job_id(job_id, label=label_enum)

    # Format response
    return {
        "job_id": job_id,
        "label_filter": label,
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size,
        "leads": [_format_lead(lead) for lead in leads],
    }


@router.get("/{job_id}/leads/{lead_id}")
async def get_lead_detail(
    job_id: str,
    lead_id: str,
    current_user: UserInDB = Depends(get_current_user),
    jobs_repo: JobsRepository = Depends(JobsRepository),
    leads_repo: LeadsRepository = Depends(LeadsRepository),
):
    """
    Get detailed information for a single lead.

    Includes all input data, derived data, and scoring breakdown.
    """
    # Verify job ownership
    job = await jobs_repo.get_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Get lead
    lead = await leads_repo.get_by_id(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    if lead.job_id != job_id:
        raise HTTPException(status_code=404, detail="Lead not found in this job")

    return _format_lead_detail(lead)


@router.get("/{job_id}/summary")
async def get_job_summary(
    job_id: str,
    current_user: UserInDB = Depends(get_current_user),
    jobs_repo: JobsRepository = Depends(JobsRepository),
    leads_repo: LeadsRepository = Depends(LeadsRepository),
):
    """
    Get summary statistics for a job.

    Returns counts by label, average scores, and other aggregated metrics.
    """
    # Verify job ownership
    job = await jobs_repo.get_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Get counts by label
    label_counts = await leads_repo.count_by_label(job_id)

    # Get score statistics
    stats = await leads_repo.get_score_stats(job_id)

    return {
        "job_id": job_id,
        "status": job.status.value,
        "total_leads": job.total_leads,
        "processed_leads": job.processed_leads,
        "counts_by_label": {
            "good": label_counts.get(LeadLabel.GOOD.value, 0),
            "risky": label_counts.get(LeadLabel.RISKY.value, 0),
            "trash": label_counts.get(LeadLabel.TRASH.value, 0),
        },
        "scores": {
            "average": stats.get("avg_score", 0),
            "min": stats.get("min_score", 0),
            "max": stats.get("max_score", 0),
        },
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


def _format_lead(lead) -> dict:
    """Format lead for list response."""
    result = {
        "id": str(lead.id) if hasattr(lead, 'id') else lead.get("_id"),
        "email": lead.input.email if hasattr(lead, 'input') else lead.get("input", {}).get("email"),
        "first_name": lead.input.first_name if hasattr(lead, 'input') else lead.get("input", {}).get("first_name"),
        "last_name": lead.input.last_name if hasattr(lead, 'input') else lead.get("input", {}).get("last_name"),
        "company": lead.input.company if hasattr(lead, 'input') else lead.get("input", {}).get("company"),
        "job_title": lead.input.job_title if hasattr(lead, 'input') else lead.get("input", {}).get("job_title"),
        "label": lead.label.value if hasattr(lead, 'label') and lead.label else None,
        "score": None,
    }

    # Add score if available
    derived = lead.derived if hasattr(lead, 'derived') else lead.get("derived")
    if derived:
        scoring = derived.scoring_result if hasattr(derived, 'scoring_result') else derived.get("scoring_result")
        if scoring:
            result["score"] = scoring.total_score if hasattr(scoring, 'total_score') else scoring.get("total_score")

    return result


def _format_lead_detail(lead) -> dict:
    """Format lead for detail response."""
    result = _format_lead(lead)

    # Add full input data
    input_data = lead.input if hasattr(lead, 'input') else lead.get("input", {})
    result["input"] = {
        "email": input_data.email if hasattr(input_data, 'email') else input_data.get("email"),
        "first_name": input_data.first_name if hasattr(input_data, 'first_name') else input_data.get("first_name"),
        "last_name": input_data.last_name if hasattr(input_data, 'last_name') else input_data.get("last_name"),
        "company": input_data.company if hasattr(input_data, 'company') else input_data.get("company"),
        "job_title": input_data.job_title if hasattr(input_data, 'job_title') else input_data.get("job_title"),
        "phone": input_data.phone if hasattr(input_data, 'phone') else input_data.get("phone"),
        "custom_fields": input_data.custom_fields if hasattr(input_data, 'custom_fields') else input_data.get("custom_fields", {}),
    }

    # Add derived data
    derived = lead.derived if hasattr(lead, 'derived') else lead.get("derived")
    if derived:
        result["derived"] = {
            "root_domain": derived.root_domain if hasattr(derived, 'root_domain') else derived.get("root_domain"),
            "precheck_result": _format_precheck(derived),
            "neverbounce_result": _format_neverbounce(derived),
            "ai_results": _format_ai_results(derived),
            "scoring_result": _format_scoring(derived),
            "company_risk_flags": _format_risk_flags(derived),
        }

    return result


def _format_precheck(derived) -> Optional[dict]:
    """Format precheck result."""
    precheck = derived.precheck_result if hasattr(derived, 'precheck_result') else derived.get("precheck_result")
    if not precheck:
        return None

    return {
        "status": precheck.status.value if hasattr(precheck, 'status') else precheck.get("status"),
        "valid_syntax": precheck.valid_syntax if hasattr(precheck, 'valid_syntax') else precheck.get("valid_syntax"),
        "has_mx": precheck.has_mx if hasattr(precheck, 'has_mx') else precheck.get("has_mx"),
        "is_role_account": precheck.is_role_account if hasattr(precheck, 'is_role_account') else precheck.get("is_role_account"),
        "is_disposable": precheck.is_disposable if hasattr(precheck, 'is_disposable') else precheck.get("is_disposable"),
    }


def _format_neverbounce(derived) -> Optional[dict]:
    """Format NeverBounce result."""
    nb = derived.neverbounce_result if hasattr(derived, 'neverbounce_result') else derived.get("neverbounce_result")
    if not nb:
        return None

    return {
        "result": nb.result.value if hasattr(nb, 'result') else nb.get("result"),
        "flags": nb.flags if hasattr(nb, 'flags') else nb.get("flags", []),
    }


def _format_ai_results(derived) -> Optional[dict]:
    """Format AI results."""
    ai = derived.ai_results if hasattr(derived, 'ai_results') else derived.get("ai_results")
    if not ai:
        return None

    result = {}

    # Decision Maker
    dm = ai.decision_maker if hasattr(ai, 'decision_maker') else ai.get("decision_maker")
    if dm:
        result["decision_maker"] = {
            "status": dm.status if hasattr(dm, 'status') else dm.get("status"),
            "is_decision_maker": dm.is_decision_maker if hasattr(dm, 'is_decision_maker') else dm.get("is_decision_maker"),
            "confidence": dm.confidence if hasattr(dm, 'confidence') else dm.get("confidence"),
            "seniority": dm.seniority.value if hasattr(dm, 'seniority') and dm.seniority else dm.get("seniority"),
            "department": dm.department.value if hasattr(dm, 'department') and dm.department else dm.get("department"),
            "reasoning": dm.reasoning if hasattr(dm, 'reasoning') else dm.get("reasoning"),
        }

    # Company Reality
    company = ai.company_reality if hasattr(ai, 'company_reality') else ai.get("company_reality")
    if company:
        result["company_reality"] = {
            "status": company.status if hasattr(company, 'status') else company.get("status"),
            "is_legitimate": company.is_legitimate if hasattr(company, 'is_legitimate') else company.get("is_legitimate"),
            "confidence": company.confidence if hasattr(company, 'confidence') else company.get("confidence"),
            "business_type": company.business_type.value if hasattr(company, 'business_type') and company.business_type else company.get("business_type"),
            "industry": company.industry if hasattr(company, 'industry') else company.get("industry"),
            "estimated_size": company.estimated_size.value if hasattr(company, 'estimated_size') and company.estimated_size else company.get("estimated_size"),
            "reasoning": company.reasoning if hasattr(company, 'reasoning') else company.get("reasoning"),
        }

    # Enrichment
    enrich = ai.enrichment if hasattr(ai, 'enrichment') else ai.get("enrichment")
    if enrich:
        result["enrichment"] = {
            "status": enrich.status if hasattr(enrich, 'status') else enrich.get("status"),
            "company_description": enrich.company_description if hasattr(enrich, 'company_description') else enrich.get("company_description"),
            "products_services": enrich.products_services if hasattr(enrich, 'products_services') else enrich.get("products_services", []),
            "technologies_mentioned": enrich.technologies_mentioned if hasattr(enrich, 'technologies_mentioned') else enrich.get("technologies_mentioned", []),
            "social_links": enrich.social_links if hasattr(enrich, 'social_links') else enrich.get("social_links", {}),
            "phone_found": enrich.phone_found if hasattr(enrich, 'phone_found') else enrich.get("phone_found"),
            "address_found": enrich.address_found if hasattr(enrich, 'address_found') else enrich.get("address_found"),
        }

    return result


def _format_scoring(derived) -> Optional[dict]:
    """Format scoring result."""
    scoring = derived.scoring_result if hasattr(derived, 'scoring_result') else derived.get("scoring_result")
    if not scoring:
        return None

    return {
        "total_score": scoring.total_score if hasattr(scoring, 'total_score') else scoring.get("total_score"),
        "label": scoring.label.value if hasattr(scoring, 'label') and scoring.label else scoring.get("label"),
        "email_score": scoring.email_score if hasattr(scoring, 'email_score') else scoring.get("email_score"),
        "dm_score": scoring.dm_score if hasattr(scoring, 'dm_score') else scoring.get("dm_score"),
        "company_score": scoring.company_score if hasattr(scoring, 'company_score') else scoring.get("company_score"),
        "enrichment_score": scoring.enrichment_score if hasattr(scoring, 'enrichment_score') else scoring.get("enrichment_score"),
        "penalties": scoring.penalties if hasattr(scoring, 'penalties') else scoring.get("penalties"),
        "breakdown": scoring.breakdown if hasattr(scoring, 'breakdown') else scoring.get("breakdown", {}),
    }


def _format_risk_flags(derived) -> List[str]:
    """Format risk flags."""
    flags = derived.company_risk_flags if hasattr(derived, 'company_risk_flags') else derived.get("company_risk_flags", [])
    if not flags:
        return []

    return [f.value if hasattr(f, 'value') else f for f in flags]
