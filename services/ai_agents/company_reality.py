"""
LeadCleaner AI - Company Reality Agent
Evaluates if a company website indicates a legitimate business.
"""

from typing import Type

from pydantic import BaseModel

from models.enums import BusinessType, SizeRange
from models.lead_types import CompanyRealityResult
from services.ai_agents.base import AIAgentBase


class CompanyRealityAgent(AIAgentBase):
    """Agent to evaluate company legitimacy from website data."""

    SYSTEM_PROMPT = """You are a B2B lead-qualification assistant.
Given website snippets (title, meta, headings, text) of a company domain, output JSON:
{
  "status": "valid" | "unknown",
  "business_type": "saas" | "agency" | "ecommerce" | "enterprise" | "smb" | "startup" | "consulting" | "other",
  "industry": "string (one word or short phrase)",
  "estimated_size": "1_10" | "11_50" | "51_200" | "201_1000" | "1000_plus" | "unknown",
  "has_contact_page": true | false,
  "has_careers_page": true | false,
  "is_legitimate": true | false,
  "confidence": 0.0-1.0,
  "reasoning": "one-line justification"
}

Rules:
- If website is parked, down, or content is thin (<100 words), status="unknown", is_legitimate=false, confidence<=0.4
- is_legitimate=true if site shows real products/services, team info, or contact details
- is_legitimate=false if site shows only generic content, placeholder text, or suspicious patterns
- Estimate size from careers listings, team page, or about us mentions
- RETURN ONLY VALID JSON, NO EXTRA TEXT"""

    def get_system_prompt(self) -> str:
        return self.SYSTEM_PROMPT

    def get_user_prompt(
        self,
        domain: str = "",
        title: str = "",
        meta_description: str = "",
        h1_texts: list = None,
        page_text: str = "",
        has_about: bool = False,
        has_careers: bool = False,
        has_contact: bool = False,
        **kwargs,
    ) -> str:
        h1_list = h1_texts or []
        h1_str = ", ".join(h1_list[:5]) if h1_list else "N/A"

        # Truncate text to ~4000 chars for token efficiency
        text_snippet = page_text[:4000] if page_text else "N/A"

        return f"""Website Analysis for: {domain}

Title: {title or "N/A"}
Meta Description: {meta_description or "N/A"}
H1 Headings: {h1_str}
Has About Page: {has_about}
Has Careers Page: {has_careers}
Has Contact Page: {has_contact}

Page Content (snippet):
{text_snippet}

Evaluate this company website and return JSON."""

    def get_result_schema(self) -> Type[BaseModel]:
        return CompanyRealityResult

    def get_fallback_result(self) -> CompanyRealityResult:
        return CompanyRealityResult(
            status="unknown",
            business_type=BusinessType.OTHER,
            industry="unknown",
            estimated_size=SizeRange.UNKNOWN,
            has_contact_page=False,
            has_careers_page=False,
            is_legitimate=False,
            confidence=0.3,
            reasoning="Unable to evaluate - API error or website unavailable",
        )


def get_cache_key(domain: str) -> str:
    """Generate cache key for company reality result."""
    return f"company:{(domain or '').lower().strip()}"
