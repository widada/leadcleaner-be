"""
LeadCleaner AI - Process Batch Task
Processes a batch of leads through the enrichment pipeline.
"""

import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

from workers.celery_app import celery_app
from db.mongo import SyncMongoClient
from db.repositories.jobs import JobsRepositorySync
from db.repositories.job_batches import JobBatchesRepositorySync
from db.repositories.leads import LeadsRepositorySync
from db.repositories.web_snapshots import WebSnapshotsRepositorySync
from models.enums import JobStatus, BatchStatus, LeadLabel
from models.lead_types import LeadWorkItem, AIResults
from services.email_hygiene import EmailHygieneService, NeverBounceService
from services.web_fetch import WebFetchServiceSync
from services.ai_agents import (
    DecisionMakerAgent,
    CompanyRealityAgent,
    EnrichmentAgent,
    dm_cache_key,
    company_cache_key,
    enrich_cache_key,
    ai_call,
)
from services.scoring import score_lead
from app.config import settings


logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="workers.process_batch")
def process_batch(self, job_id: str, batch_id: str, lead_ids: List[str]) -> dict:
    """
    Process a batch of leads through the enrichment pipeline.

    Pipeline per lead:
    1. Email precheck (syntax, MX, role/disposable detection)
    2. NeverBounce verification
    3. Web fetch (company website)
    4. AI agents (decision maker, company reality, enrichment)
    5. Scoring

    Args:
        job_id: Parent job ID
        batch_id: Batch ID
        lead_ids: List of lead IDs in this batch

    Returns:
        dict with processing results
    """
    logger.info(f"Processing batch {batch_id} for job {job_id}: {len(lead_ids)} leads")

    # Initialize services
    mongo_client = SyncMongoClient()
    jobs_repo = JobsRepositorySync(mongo_client)
    batches_repo = JobBatchesRepositorySync(mongo_client)
    leads_repo = LeadsRepositorySync(mongo_client)
    snapshots_repo = WebSnapshotsRepositorySync(mongo_client)

    email_service = EmailHygieneService()
    neverbounce_service = NeverBounceService()
    web_fetch = WebFetchServiceSync(snapshots_repo)

    # AI agents
    dm_agent = DecisionMakerAgent()
    company_agent = CompanyRealityAgent()
    enrich_agent = EnrichmentAgent()

    # Caches for this batch
    dm_cache: Dict[str, Any] = {}
    company_cache: Dict[str, Any] = {}
    enrich_cache: Dict[str, Any] = {}

    # Try to start batch (idempotency check)
    if not batches_repo.try_start(batch_id):
        logger.warning(f"Batch {batch_id} already started, skipping")
        return {"status": "skipped", "batch_id": batch_id}

    # Check job status
    job = jobs_repo.get_by_id(job_id)
    if not job or job.status == JobStatus.CANCELLED:
        logger.info(f"Job {job_id} cancelled, skipping batch {batch_id}")
        batches_repo.mark_completed(batch_id, processed=0, failed=len(lead_ids))
        return {"status": "cancelled", "batch_id": batch_id}

    processed = 0
    failed = 0
    results = {
        LeadLabel.GOOD.value: 0,
        LeadLabel.RISKY.value: 0,
        LeadLabel.TRASH.value: 0,
    }

    for lead_id in lead_ids:
        try:
            # Check for cancellation periodically
            if processed > 0 and processed % 50 == 0:
                job = jobs_repo.get_by_id(job_id)
                if job and job.status == JobStatus.CANCELLED:
                    logger.info(f"Job {job_id} cancelled during batch processing")
                    break

            lead = leads_repo.get_by_id(lead_id)
            if not lead:
                logger.warning(f"Lead {lead_id} not found")
                failed += 1
                continue

            # Process lead through pipeline
            lead = _process_lead(
                lead=lead,
                email_service=email_service,
                neverbounce_service=neverbounce_service,
                web_fetch=web_fetch,
                dm_agent=dm_agent,
                company_agent=company_agent,
                enrich_agent=enrich_agent,
                dm_cache=dm_cache,
                company_cache=company_cache,
                enrich_cache=enrich_cache,
            )

            # Update lead in DB
            leads_repo.update(lead_id, lead)

            processed += 1
            if lead.derived and lead.derived.scoring_result:
                label = lead.derived.scoring_result.label.value
                results[label] = results.get(label, 0) + 1

        except Exception as e:
            logger.exception(f"Error processing lead {lead_id}: {str(e)}")
            failed += 1

    # Update batch status
    batches_repo.mark_completed(batch_id, processed=processed, failed=failed)

    # Update job progress
    jobs_repo.increment_processed(job_id, processed)

    logger.info(
        f"Batch {batch_id} completed: {processed} processed, {failed} failed, "
        f"results: {results}"
    )

    return {
        "status": "completed",
        "batch_id": batch_id,
        "processed": processed,
        "failed": failed,
        "results": results,
    }


def _process_lead(
    lead: LeadWorkItem,
    email_service: EmailHygieneService,
    neverbounce_service: NeverBounceService,
    web_fetch: WebFetchServiceSync,
    dm_agent: DecisionMakerAgent,
    company_agent: CompanyRealityAgent,
    enrich_agent: EnrichmentAgent,
    dm_cache: Dict[str, Any],
    company_cache: Dict[str, Any],
    enrich_cache: Dict[str, Any],
) -> LeadWorkItem:
    """
    Process a single lead through the enrichment pipeline.

    Returns updated lead with all derived data.
    """
    email = lead.input.email
    company = lead.input.company or ""
    job_title = lead.input.job_title or ""

    # Ensure derived exists
    if not lead.derived:
        from models.lead_types import LeadDerived
        lead.derived = LeadDerived()

    # 1. Email Precheck
    logger.debug(f"Email precheck for: {email}")
    precheck_result = email_service.precheck(email)
    lead.derived.precheck_result = precheck_result
    lead.derived.root_domain = precheck_result.root_domain

    # 2. NeverBounce verification (if email passed precheck)
    if precheck_result.valid_syntax and precheck_result.has_mx:
        logger.debug(f"NeverBounce verify for: {email}")
        nb_result = neverbounce_service.verify_single(email)
        lead.derived.neverbounce_result = nb_result

    # 3. Web fetch (if we have a domain)
    snapshot = None
    if lead.derived.root_domain:
        domain = lead.derived.root_domain
        logger.debug(f"Web fetch for: {domain}")
        snapshot = web_fetch.get_or_fetch_snapshot(domain)

        if snapshot:
            # Extract flags
            lead.derived.company_risk_flags = snapshot.flags
            lead.derived.web_snapshot_id = str(snapshot.id) if hasattr(snapshot, 'id') else None

    # 4. AI Agents
    ai_results = AIResults()

    # 4a. Decision Maker Agent
    cache_key = dm_cache_key(job_title, company)
    dm_result = ai_call(
        dm_agent,
        cache=dm_cache,
        cache_key=cache_key,
        first_name=lead.input.first_name or "",
        last_name=lead.input.last_name or "",
        job_title=job_title,
        company=company,
    )
    ai_results.decision_maker = dm_result

    # 4b. Company Reality Agent (if we have website data)
    if snapshot and snapshot.main_page:
        domain = lead.derived.root_domain or ""
        cache_key = company_cache_key(domain)

        company_result = ai_call(
            company_agent,
            cache=company_cache,
            cache_key=cache_key,
            domain=domain,
            title=snapshot.main_page.get("title", ""),
            meta_description=snapshot.main_page.get("meta_description", ""),
            h1_texts=snapshot.main_page.get("h1_texts", []),
            page_text=snapshot.main_page.get("text_content", ""),
            has_about=snapshot.about_page is not None,
            has_careers=snapshot.careers_page is not None,
            has_contact=snapshot.contact_page is not None,
        )
        ai_results.company_reality = company_result

        # 4c. Enrichment Agent
        cache_key = enrich_cache_key(domain)
        enrich_result = ai_call(
            enrich_agent,
            cache=enrich_cache,
            cache_key=cache_key,
            domain=domain,
            title=snapshot.main_page.get("title", ""),
            meta_description=snapshot.main_page.get("meta_description", ""),
            page_text=snapshot.main_page.get("text_content", ""),
            about_text=snapshot.about_page.get("text_content", "") if snapshot.about_page else "",
            contact_text=snapshot.contact_page.get("text_content", "") if snapshot.contact_page else "",
        )
        ai_results.enrichment = enrich_result

    lead.derived.ai_results = ai_results

    # 5. Scoring
    scoring_result = score_lead(lead)
    lead.derived.scoring_result = scoring_result
    lead.label = scoring_result.label

    # Update timestamp
    lead.derived.processed_at = datetime.now(timezone.utc)

    return lead
