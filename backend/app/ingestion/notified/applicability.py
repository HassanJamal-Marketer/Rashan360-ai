"""Deterministic applicability lookup for official notified price rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.pricing import NotifiedPriceRule, SourceDocument


@dataclass
class ApplicabilityResult:
    outcome: str  # APPLICABLE_VERIFIED_RULE | NO_APPLICABLE_RULE | INSUFFICIENT_INFORMATION | UNVERIFIED_RULE | CONFLICTING_RULES
    applicable_rule_found: bool
    applicable_rule_id: str | None = None
    maximum_price_minor: int | None = None
    source_reference: str | None = None
    effective_start: date | None = None
    effective_end: date | None = None
    applicability_evidence: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    conflicting_rule_ids: list[str] = field(default_factory=list)
    verification_status: str = "unverified"


class NotifiedPriceApplicabilityService:
    """Determine whether a verified district notified maximum applies to a transaction."""

    def lookup(
        self,
        db: Session,
        *,
        canonical_product_id: str | None,
        district: str | None,
        transaction_date: date | None,
        grade: str | None = None,
        specification: str | None = None,
        package_quantity: Decimal | None = None,
        retail_context: str | None = None,
    ) -> ApplicabilityResult:
        missing: list[str] = []
        if not canonical_product_id:
            missing.append("canonical_product_id")
        if not district or not district.strip():
            missing.append("district")
        if transaction_date is None:
            missing.append("transaction_date")

        if missing:
            return ApplicabilityResult(
                outcome="INSUFFICIENT_INFORMATION",
                applicable_rule_found=False,
                missing_information=missing,
            )

        assert canonical_product_id is not None
        assert district is not None
        assert transaction_date is not None

        candidates = db.scalars(
            select(NotifiedPriceRule).where(
                NotifiedPriceRule.canonical_product_id == canonical_product_id,
                func.lower(NotifiedPriceRule.district) == district.strip().lower(),
                NotifiedPriceRule.effective_start <= transaction_date,
            )
        ).all()

        # Filter out expired notifications and mismatched grades/contexts
        matching: list[NotifiedPriceRule] = []
        for rule in candidates:
            if rule.effective_end is not None and transaction_date > rule.effective_end:
                continue
            if rule.applicable_product_grade and grade:
                if rule.applicable_product_grade.strip().lower() != grade.strip().lower():
                    continue
            elif rule.applicable_product_grade and not grade:
                continue
            if rule.applicable_retail_context and retail_context:
                if rule.applicable_retail_context.strip().lower() != retail_context.strip().lower():
                    continue
            if package_quantity is not None and Decimal(rule.package_quantity) != package_quantity:
                continue
            matching.append(rule)

        if not matching:
            return ApplicabilityResult(
                outcome="NO_APPLICABLE_RULE",
                applicable_rule_found=False,
                applicability_evidence=[
                    f"No active notification found for product '{canonical_product_id}' in district '{district}' on {transaction_date.isoformat()}."
                ],
            )

        verified = [r for r in matching if r.verification_status == "verified_official"]
        if not verified:
            return ApplicabilityResult(
                outcome="UNVERIFIED_RULE",
                applicable_rule_found=False,
                applicable_rule_id=matching[0].id,
                verification_status=matching[0].verification_status,
                applicability_evidence=[
                    "Matching rule exists but has not been verified as an authentic official notification."
                ],
            )

        if len(verified) > 1:
            distinct_caps = {r.maximum_price_minor for r in verified}
            if len(distinct_caps) > 1:
                return ApplicabilityResult(
                    outcome="CONFLICTING_RULES",
                    applicable_rule_found=False,
                    conflicting_rule_ids=[r.id for r in verified],
                    verification_status="conflicting",
                    applicability_evidence=[
                        "Multiple active verified notifications specify conflicting maximum prices."
                    ],
                )

        rule = verified[0]
        doc = db.get(SourceDocument, rule.source_document_id)
        return ApplicabilityResult(
            outcome="APPLICABLE_VERIFIED_RULE",
            applicable_rule_found=True,
            applicable_rule_id=rule.id,
            maximum_price_minor=rule.maximum_price_minor,
            source_reference=doc.document_title if doc else rule.source_document_id,
            effective_start=rule.effective_start,
            effective_end=rule.effective_end,
            verification_status=rule.verification_status,
            applicability_evidence=[
                f"Matched verified notification for district '{rule.district}' effective {rule.effective_start.isoformat()}."
            ],
        )
