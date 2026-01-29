"""
LeadCleaner AI - Enrichment Agent
Enriches leads with additional data from website content.
"""

from typing import List, Optional, Type

from pydantic import BaseModel

from models.lead_types import EnrichmentResult
from services.ai_agents.base import AIAgentBase


class EnrichmentAgent(AIAgentBase):
    """Agent to enrich leads with data from website content."""

    SYSTEM_PROMPT = """You are a B2B lead enrichment assistant.
Given website content of a company, extract and return JSON:
{
  "status": "valid" | "unknown",
  "company_description": "1-2 sentence description of what the company does",
  "products_services": ["list", "of", "main", "offerings"],
  "technologies_mentioned": ["tech", "stack", "items"],
  "social_links": {
    "linkedin": "url or null",
    "twitter": "url or null",
    "facebook": "url or null"
  },
  "phone_found": "phone number or null",
  "address_found": "address or null",
  "confidence": 0.0-1.0
}

Rules:
- Extract only information actually present in the content
- If website has minimal content, status="unknown", confidence<=0.4
- technologies_mentioned: look for tech/platform names (AWS, Salesforce, etc.)
- phone_found: extract phone numbers from contact info
- address_found: extract physical addresses if present
- social_links: extract actual URLs, not guesses
- RETURN ONLY VALID JSON, NO EXTRA TEXT"""

    def get_system_prompt(self) -> str:
        return self.SYSTEM_PROMPT

    def get_user_prompt(
        self,
        domain: str = "",
        title: str = "",
        meta_description: str = "",
        page_text: str = "",
        about_text: str = "",
        contact_text: str = "",
        **kwargs,
    ) -> str:
        # Combine texts with truncation to ~6000 chars total
        combined_text = ""

        if page_text:
            combined_text += f"Main Page:\n{page_text[:3000]}\n\n"

        if about_text:
            combined_text += f"About Page:\n{about_text[:1500]}\n\n"

        if contact_text:
            combined_text += f"Contact Page:\n{contact_text[:1500]}\n\n"

        if not combined_text:
            combined_text = "No content available"

        return f"""Enrich lead data for company: {domain}

Title: {title or "N/A"}
Meta Description: {meta_description or "N/A"}

Website Content:
{combined_text}

Extract enrichment data and return JSON."""

    def get_result_schema(self) -> Type[BaseModel]:
        return EnrichmentResult

    def get_fallback_result(self) -> EnrichmentResult:
        return EnrichmentResult(
            status="unknown",
            company_description=None,
            products_services=[],
            technologies_mentioned=[],
            social_links={},
            phone_found=None,
            address_found=None,
            confidence=0.3,
        )


def get_cache_key(domain: str) -> str:
    """Generate cache key for enrichment result."""
    return f"enrich:{(domain or '').lower().strip()}"
