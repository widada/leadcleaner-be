"""
LeadCleaner AI - Decision Maker Agent
Evaluates if a lead is a genuine decision-maker.
"""

from typing import Optional, Type

from pydantic import BaseModel

from models.enums import Seniority, Department
from models.lead_types import DecisionMakerResult
from services.ai_agents.base import AIAgentBase


class DecisionMakerAgent(AIAgentBase):
    """Agent to determine if a lead is a decision-maker."""

    SYSTEM_PROMPT = """You are a B2B lead-qualification assistant.
Given a lead's name, job_title, and company, output JSON:
{
  "status": "valid" | "unknown",
  "seniority": "c_level" | "vp" | "director" | "manager" | "individual" | "other",
  "department": "executive" | "marketing" | "sales" | "it" | "hr" | "finance" | "operations" | "other",
  "is_decision_maker": true | false,
  "confidence": 0.0-1.0,
  "reasoning": "one-line justification"
}

Rules:
- If job_title is empty or unclear, status="unknown", confidence<=0.4
- is_decision_maker=true if seniority in [c_level, vp, director] or title contains budget/purchasing authority signals
- Use confidence 0.8+ only if title is unambiguous
- RETURN ONLY VALID JSON, NO EXTRA TEXT"""

    def get_system_prompt(self) -> str:
        return self.SYSTEM_PROMPT

    def get_user_prompt(
        self,
        first_name: str = "",
        last_name: str = "",
        job_title: str = "",
        company: str = "",
        **kwargs,
    ) -> str:
        name = f"{first_name} {last_name}".strip() or "Unknown"
        return f"""Lead:
- Name: {name}
- Job Title: {job_title or "N/A"}
- Company: {company or "N/A"}

Evaluate this lead and return JSON."""

    def get_result_schema(self) -> Type[BaseModel]:
        return DecisionMakerResult

    def get_fallback_result(self) -> DecisionMakerResult:
        return DecisionMakerResult(
            status="unknown",
            seniority=Seniority.OTHER,
            department=Department.OTHER,
            is_decision_maker=False,
            confidence=0.3,
            reasoning="Unable to evaluate - API error or missing data",
        )


def get_cache_key(job_title: str, company: str) -> str:
    """Generate cache key for decision maker result."""
    title_normalized = (job_title or "").lower().strip()
    company_normalized = (company or "").lower().strip()
    return f"dm:{title_normalized}|{company_normalized}"
