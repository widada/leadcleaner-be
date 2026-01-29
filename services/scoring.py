"""
LeadCleaner AI - Scoring Service
Deterministic scoring to classify leads as GOOD/RISKY/TRASH.
"""

import logging
from typing import Optional

from models.enums import (
    LeadLabel,
    EmailPrecheckStatus,
    NeverBounceStatus,
    Seniority,
    CompanyRiskFlag,
)
from models.lead_types import (
    LeadWorkItem,
    ScoringResult,
    PrecheckResult,
    NeverBounceResult,
    DecisionMakerResult,
    CompanyRealityResult,
)
from app.config import settings


logger = logging.getLogger(__name__)


class ScoringService:
    """Service for scoring leads and assigning labels."""

    # Score weights (must sum to 100)
    WEIGHT_EMAIL = 40  # Email verification weight
    WEIGHT_DECISION_MAKER = 30  # Decision maker score weight
    WEIGHT_COMPANY = 20  # Company reality weight
    WEIGHT_ENRICHMENT = 10  # Enrichment data weight

    # Thresholds
    GOOD_THRESHOLD = 70
    RISKY_THRESHOLD = 40

    # Penalties
    PENALTY_RISKY_EMAIL = 20
    PENALTY_DM_LOW_CONFIDENCE = 10
    PENALTY_COMPANY_RISK = 15  # Per risk flag

    # Risk flags that trigger company penalties
    RISKY_FLAGS = {
        CompanyRiskFlag.SITE_DOWN,
        CompanyRiskFlag.PARKED_DOMAIN,
        CompanyRiskFlag.THIN_CONTENT,
        CompanyRiskFlag.SUSPICIOUS_KEYWORDS,
        CompanyRiskFlag.BRAND_IMPERSONATION,
    }

    def score_lead(self, lead: LeadWorkItem) -> ScoringResult:
        """
        Calculate lead score and assign label.

        Args:
            lead: LeadWorkItem with all processing results

        Returns:
            ScoringResult with total_score, label, and breakdown
        """
        # Initialize component scores
        email_score = 0
        dm_score = 0
        company_score = 0
        enrichment_score = 0
        penalties = 0
        breakdown = {}

        # 1. Email Score (40 points max)
        email_score, email_breakdown = self._score_email(lead)
        breakdown.update(email_breakdown)

        # 2. Decision Maker Score (30 points max)
        dm_score, dm_breakdown = self._score_decision_maker(lead)
        breakdown.update(dm_breakdown)

        # 3. Company Reality Score (20 points max)
        company_score, company_breakdown = self._score_company(lead)
        breakdown.update(company_breakdown)

        # 4. Enrichment Score (10 points max)
        enrichment_score, enrich_breakdown = self._score_enrichment(lead)
        breakdown.update(enrich_breakdown)

        # 5. Calculate penalties
        penalties, penalty_breakdown = self._calculate_penalties(lead)
        breakdown.update(penalty_breakdown)

        # Calculate total
        raw_score = email_score + dm_score + company_score + enrichment_score
        total_score = max(0, raw_score - penalties)

        # Determine label
        label = self._determine_label(total_score, lead)

        return ScoringResult(
            total_score=total_score,
            label=label,
            email_score=email_score,
            dm_score=dm_score,
            company_score=company_score,
            enrichment_score=enrichment_score,
            penalties=penalties,
            breakdown=breakdown,
        )

    def _score_email(self, lead: LeadWorkItem) -> tuple[int, dict]:
        """Score email verification results."""
        score = 0
        breakdown = {}

        # Check precheck result
        precheck = lead.derived.precheck_result if lead.derived else None
        neverbounce = lead.derived.neverbounce_result if lead.derived else None

        if precheck:
            if precheck.status == EmailPrecheckStatus.VALID:
                score += 15
                breakdown["precheck"] = "valid (+15)"
            elif precheck.status == EmailPrecheckStatus.ROLE_ACCOUNT:
                score += 5
                breakdown["precheck"] = "role_account (+5)"
            elif precheck.status == EmailPrecheckStatus.DISPOSABLE:
                score += 0
                breakdown["precheck"] = "disposable (+0)"
            elif precheck.status == EmailPrecheckStatus.NO_MX:
                score += 0
                breakdown["precheck"] = "no_mx (+0)"
            else:
                breakdown["precheck"] = f"{precheck.status} (+0)"
        else:
            breakdown["precheck"] = "missing (+0)"

        # Check NeverBounce result
        if neverbounce:
            if neverbounce.result == NeverBounceStatus.VALID:
                score += 25
                breakdown["neverbounce"] = "valid (+25)"
            elif neverbounce.result == NeverBounceStatus.CATCHALL:
                score += 15
                breakdown["neverbounce"] = "catchall (+15)"
            elif neverbounce.result == NeverBounceStatus.UNKNOWN:
                score += 10
                breakdown["neverbounce"] = "unknown (+10)"
            elif neverbounce.result == NeverBounceStatus.INVALID:
                score += 0
                breakdown["neverbounce"] = "invalid (+0)"
            elif neverbounce.result == NeverBounceStatus.DISPOSABLE:
                score += 0
                breakdown["neverbounce"] = "disposable (+0)"
            else:
                breakdown["neverbounce"] = f"{neverbounce.result} (+0)"
        else:
            breakdown["neverbounce"] = "missing (+0)"

        breakdown["email_total"] = score
        return min(score, self.WEIGHT_EMAIL), breakdown

    def _score_decision_maker(self, lead: LeadWorkItem) -> tuple[int, dict]:
        """Score decision maker evaluation."""
        score = 0
        breakdown = {}

        ai_results = lead.derived.ai_results if lead.derived else None
        dm_result = ai_results.decision_maker if ai_results else None

        if not dm_result or dm_result.status == "unknown":
            breakdown["dm_status"] = "unknown (+0)"
            return 0, breakdown

        # Base score from is_decision_maker
        if dm_result.is_decision_maker:
            score += 20
            breakdown["dm_is_decision_maker"] = "true (+20)"
        else:
            score += 5
            breakdown["dm_is_decision_maker"] = "false (+5)"

        # Confidence bonus
        if dm_result.confidence >= 0.8:
            score += 10
            breakdown["dm_confidence"] = f"{dm_result.confidence:.2f} (+10)"
        elif dm_result.confidence >= 0.6:
            score += 5
            breakdown["dm_confidence"] = f"{dm_result.confidence:.2f} (+5)"
        else:
            breakdown["dm_confidence"] = f"{dm_result.confidence:.2f} (+0)"

        # Seniority bonus
        if dm_result.seniority in [Seniority.C_LEVEL, Seniority.VP]:
            # Already captured in is_decision_maker
            pass

        breakdown["dm_total"] = score
        return min(score, self.WEIGHT_DECISION_MAKER), breakdown

    def _score_company(self, lead: LeadWorkItem) -> tuple[int, dict]:
        """Score company reality evaluation."""
        score = 0
        breakdown = {}

        ai_results = lead.derived.ai_results if lead.derived else None
        company_result = ai_results.company_reality if ai_results else None

        if not company_result or company_result.status == "unknown":
            breakdown["company_status"] = "unknown (+0)"
            return 0, breakdown

        # Base score from is_legitimate
        if company_result.is_legitimate:
            score += 12
            breakdown["company_legitimate"] = "true (+12)"
        else:
            score += 0
            breakdown["company_legitimate"] = "false (+0)"

        # Confidence bonus
        if company_result.confidence >= 0.8:
            score += 5
            breakdown["company_confidence"] = f"{company_result.confidence:.2f} (+5)"
        elif company_result.confidence >= 0.6:
            score += 3
            breakdown["company_confidence"] = f"{company_result.confidence:.2f} (+3)"
        else:
            breakdown["company_confidence"] = f"{company_result.confidence:.2f} (+0)"

        # Has contact/careers pages
        if company_result.has_contact_page:
            score += 2
            breakdown["company_contact_page"] = "yes (+2)"

        if company_result.has_careers_page:
            score += 1
            breakdown["company_careers_page"] = "yes (+1)"

        breakdown["company_total"] = score
        return min(score, self.WEIGHT_COMPANY), breakdown

    def _score_enrichment(self, lead: LeadWorkItem) -> tuple[int, dict]:
        """Score enrichment data completeness."""
        score = 0
        breakdown = {}

        ai_results = lead.derived.ai_results if lead.derived else None
        enrichment = ai_results.enrichment if ai_results else None

        if not enrichment or enrichment.status == "unknown":
            breakdown["enrichment_status"] = "unknown (+0)"
            return 0, breakdown

        # Company description found
        if enrichment.company_description:
            score += 3
            breakdown["enrichment_description"] = "found (+3)"

        # Products/services found
        if enrichment.products_services and len(enrichment.products_services) > 0:
            score += 2
            breakdown["enrichment_products"] = f"{len(enrichment.products_services)} items (+2)"

        # Contact info found
        if enrichment.phone_found:
            score += 2
            breakdown["enrichment_phone"] = "found (+2)"

        if enrichment.address_found:
            score += 1
            breakdown["enrichment_address"] = "found (+1)"

        # Social links found
        if enrichment.social_links:
            social_count = sum(1 for v in enrichment.social_links.values() if v)
            if social_count > 0:
                score += min(social_count, 2)
                breakdown["enrichment_social"] = f"{social_count} links (+{min(social_count, 2)})"

        breakdown["enrichment_total"] = score
        return min(score, self.WEIGHT_ENRICHMENT), breakdown

    def _calculate_penalties(self, lead: LeadWorkItem) -> tuple[int, dict]:
        """Calculate penalties for risky signals."""
        penalties = 0
        breakdown = {}

        derived = lead.derived
        if not derived:
            return 0, breakdown

        # Email penalties
        precheck = derived.precheck_result
        neverbounce = derived.neverbounce_result

        if precheck:
            if precheck.status == EmailPrecheckStatus.DISPOSABLE:
                penalties += 30
                breakdown["penalty_disposable_email"] = 30
            elif precheck.status == EmailPrecheckStatus.ROLE_ACCOUNT:
                penalties += 10
                breakdown["penalty_role_email"] = 10

        if neverbounce:
            if neverbounce.result == NeverBounceStatus.INVALID:
                penalties += 40
                breakdown["penalty_invalid_email"] = 40
            elif neverbounce.result == NeverBounceStatus.CATCHALL:
                penalties += 10
                breakdown["penalty_catchall"] = 10

        # Company risk flags
        if derived.company_risk_flags:
            for flag in derived.company_risk_flags:
                if flag in self.RISKY_FLAGS:
                    penalties += self.PENALTY_COMPANY_RISK
                    breakdown[f"penalty_{flag.value}"] = self.PENALTY_COMPANY_RISK

        # Low DM confidence penalty
        ai_results = derived.ai_results
        if ai_results and ai_results.decision_maker:
            dm = ai_results.decision_maker
            if dm.status != "unknown" and dm.confidence < 0.5:
                penalties += self.PENALTY_DM_LOW_CONFIDENCE
                breakdown["penalty_low_dm_confidence"] = self.PENALTY_DM_LOW_CONFIDENCE

        breakdown["total_penalties"] = penalties
        return penalties, breakdown

    def _determine_label(self, score: int, lead: LeadWorkItem) -> LeadLabel:
        """
        Determine final label based on score and hard rules.

        Some conditions result in automatic TRASH regardless of score.
        """
        derived = lead.derived

        # Hard TRASH rules (override score)
        if derived:
            # Invalid email = TRASH
            if derived.neverbounce_result:
                if derived.neverbounce_result.result == NeverBounceStatus.INVALID:
                    return LeadLabel.TRASH

            # Disposable email = TRASH
            if derived.precheck_result:
                if derived.precheck_result.status == EmailPrecheckStatus.DISPOSABLE:
                    return LeadLabel.TRASH

            # Site down + no MX = TRASH
            if derived.company_risk_flags:
                site_down = CompanyRiskFlag.SITE_DOWN in derived.company_risk_flags
                if site_down and derived.precheck_result:
                    if derived.precheck_result.status == EmailPrecheckStatus.NO_MX:
                        return LeadLabel.TRASH

        # Score-based classification
        if score >= self.GOOD_THRESHOLD:
            return LeadLabel.GOOD
        elif score >= self.RISKY_THRESHOLD:
            return LeadLabel.RISKY
        else:
            return LeadLabel.TRASH


# Module-level instance
scoring_service = ScoringService()


def score_lead(lead: LeadWorkItem) -> ScoringResult:
    """Convenience function to score a lead."""
    return scoring_service.score_lead(lead)
