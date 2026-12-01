"""Layer 3: Verified official notified-price verification.

Reuses NotifiedPriceApplicabilityService and UnitConverter.
Rules:
- Uses ONLY applicable verified official rules (verification_status == 'verified_official').
- Distinguishes NO_APPLICABLE_VERIFIED_RULE, EXPIRED_RULE, UNVERIFIED_RULE,
  INSUFFICIENT_INFORMATION, CONFLICTING_RULES, WITHIN_NOTIFIED_LIMIT,
  and POTENTIAL_NOTIFIED_PRICE_VIOLATION.
- Never invents legal maximums and never bypasses blocked government sources (Punjab DOI).
- Uses cautious non-accusatory language; a potential violation is not a final legal determination.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ingestion.notified.applicability import NotifiedPriceApplicabilityService
from app.models.pricing import NotifiedPriceRule, SourceDocument
from app.services.unit_converter import UnitConversionError, UnitConverter
from app.utils.finance import minor_to_pkr_str

NotifiedAuditOutcome = Literal[
    "WITHIN_NOTIFIED_LIMIT",
    "POTENTIAL_NOTIFIED_PRICE_VIOLATION",
    "NO_APPLICABLE_VERIFIED_RULE",
    "EXPIRED_RULE",
    "UNVERIFIED_RULE",
    "INSUFFICIENT_INFORMATION",
    "CONFLICTING_RULES",
]


@dataclass(frozen=True)
class NotifiedPriceAuditResult:
    outcome: NotifiedAuditOutcome
    receipt_item_id: str | None
    product_name: str
    canonical_product_id: str | None
    jurisdiction: str | None
    transaction_date: str | None
    receipt_normalized_unit_price_minor: int | None = None
    applicable_maximum_unit_price_minor: int | None = None
    comparison_unit: str | None = None
    purchased_quantity_in_rule_unit: str | None = None
    estimated_difference_minor: int | None = None
    rule_id: str | None = None
    source_document: str | None = None
    effective_start: str | None = None
    effective_end: str | None = None
    explanation: str = ""
    applicability_notes: list[str] = field(default_factory=list)
    review_required: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "outcome": self.outcome,
            "receipt_item_id": self.receipt_item_id,
            "product_name": self.product_name,
            "canonical_product_id": self.canonical_product_id,
            "jurisdiction": self.jurisdiction,
            "transaction_date": self.transaction_date,
            "receipt_normalized_unit_price_minor": self.receipt_normalized_unit_price_minor,
            "receipt_normalized_unit_price_pkr": (
                minor_to_pkr_str(self.receipt_normalized_unit_price_minor)
                if self.receipt_normalized_unit_price_minor is not None
                else None
            ),
            "applicable_maximum_unit_price_minor": self.applicable_maximum_unit_price_minor,
            "applicable_maximum_unit_price_pkr": (
                minor_to_pkr_str(self.applicable_maximum_unit_price_minor)
                if self.applicable_maximum_unit_price_minor is not None
                else None
            ),
            "comparison_unit": self.comparison_unit,
            "purchased_quantity_in_rule_unit": self.purchased_quantity_in_rule_unit,
            "estimated_difference_minor": self.estimated_difference_minor,
            "estimated_difference_pkr": (
                minor_to_pkr_str(self.estimated_difference_minor)
                if self.estimated_difference_minor is not None
                else None
            ),
            "rule_id": self.rule_id,
            "source_document": self.source_document,
            "effective_start": self.effective_start,
            "effective_end": self.effective_end,
            "explanation": self.explanation,
            "applicability_notes": self.applicability_notes,
            "review_required": self.review_required,
        }


class NotifiedPriceAuditService:
    """Layer 3 notified-price verifier backed by NotifiedPriceApplicabilityService."""

    def __init__(self) -> None:
        self._applicability = NotifiedPriceApplicabilityService()
        self._converter = UnitConverter()

    def audit_item(
        self,
        db: Session,
        *,
        receipt_item_id: str | None,
        product_name: str,
        canonical_product_id: str | None,
        district: str | None,
        transaction_date: date | None,
        quantity: Decimal,
        unit: str,
        line_total_minor: int,
        grade: str | None = None,
        retail_context: str | None = None,
    ) -> NotifiedPriceAuditResult:
        tx_iso = transaction_date.isoformat() if transaction_date else None
        app_res = self._applicability.lookup(
            db,
            canonical_product_id=canonical_product_id,
            district=district,
            transaction_date=transaction_date,
            grade=grade,
            retail_context=retail_context,
        )

        if app_res.outcome == "INSUFFICIENT_INFORMATION":
            return NotifiedPriceAuditResult(
                outcome="INSUFFICIENT_INFORMATION",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                jurisdiction=district,
                transaction_date=tx_iso,
                explanation=(
                    "Cannot evaluate official notified-price compliance because required fields are missing: "
                    + ", ".join(app_res.missing_information)
                    + "."
                ),
                applicability_notes=app_res.applicability_evidence,
                review_required=True,
            )

        if app_res.outcome == "NO_APPLICABLE_RULE":
            # Check whether an expired verified rule exists for this product + district
            assert canonical_product_id is not None and district is not None and transaction_date is not None
            expired_rule = db.scalar(
                select(NotifiedPriceRule).where(
                    NotifiedPriceRule.canonical_product_id == canonical_product_id,
                    func.lower(NotifiedPriceRule.district) == district.strip().lower(),
                    NotifiedPriceRule.verification_status == "verified_official",
                    NotifiedPriceRule.effective_end.is_not(None),
                    NotifiedPriceRule.effective_end < transaction_date,
                )
            )
            if expired_rule is not None:
                doc = db.get(SourceDocument, expired_rule.source_document_id)
                return NotifiedPriceAuditResult(
                    outcome="EXPIRED_RULE",
                    receipt_item_id=receipt_item_id,
                    product_name=product_name,
                    canonical_product_id=canonical_product_id,
                    jurisdiction=district,
                    transaction_date=tx_iso,
                    rule_id=expired_rule.id,
                    source_document=doc.document_title if doc else expired_rule.source_document_id,
                    effective_start=expired_rule.effective_start.isoformat(),
                    effective_end=(
                        expired_rule.effective_end.isoformat() if expired_rule.effective_end else None
                    ),
                    explanation=(
                        f"A previously verified notification for '{product_name}' in {district} expired on "
                        f"{expired_rule.effective_end.isoformat() if expired_rule.effective_end else 'an earlier date'} "
                        f"and does not apply to a receipt dated {tx_iso}."
                    ),
                    applicability_notes=["Expired notifications cannot be used to assert legal overcharging."],
                    review_required=False,
                )
            return NotifiedPriceAuditResult(
                outcome="NO_APPLICABLE_VERIFIED_RULE",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                jurisdiction=district,
                transaction_date=tx_iso,
                explanation=(
                    f"No active verified official notified-price rule is available for '{product_name}' "
                    f"in {district} on {tx_iso}. Statistical PBS benchmarks are shown separately and are not legal caps."
                ),
                applicability_notes=app_res.applicability_evidence,
                review_required=False,
            )

        if app_res.outcome == "UNVERIFIED_RULE":
            return NotifiedPriceAuditResult(
                outcome="UNVERIFIED_RULE",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                jurisdiction=district,
                transaction_date=tx_iso,
                rule_id=app_res.applicable_rule_id,
                explanation="A matching notification record exists but is unverified and cannot be used for legal comparison.",
                applicability_notes=app_res.applicability_evidence,
                review_required=True,
            )

        if app_res.outcome == "CONFLICTING_RULES":
            return NotifiedPriceAuditResult(
                outcome="CONFLICTING_RULES",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                jurisdiction=district,
                transaction_date=tx_iso,
                explanation=(
                    "Multiple verified official notifications conflict for this product, district, and date. "
                    "No legal finding can be reported until the governing notification is clarified."
                ),
                applicability_notes=app_res.applicability_evidence,
                review_required=True,
            )

        # Applicable verified rule found -> normalize both receipt and rule to canonical unit
        assert app_res.applicable_rule_id is not None
        rule = db.get(NotifiedPriceRule, app_res.applicable_rule_id)
        if rule is None:
            return NotifiedPriceAuditResult(
                outcome="NO_APPLICABLE_VERIFIED_RULE",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                jurisdiction=district,
                transaction_date=tx_iso,
                explanation="Referenced verified notified rule could not be loaded.",
                review_required=True,
            )

        try:
            rec_conv = self._converter.to_canonical(quantity, unit)
            rule_conv = self._converter.to_canonical(Decimal(rule.package_quantity), rule.package_unit)
        except UnitConversionError as exc:
            return NotifiedPriceAuditResult(
                outcome="INSUFFICIENT_INFORMATION",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                jurisdiction=district,
                transaction_date=tx_iso,
                rule_id=rule.id,
                source_document=app_res.source_reference,
                explanation=f"Unit conversion failed when comparing receipt unit '{unit}' against notified rule unit '{rule.package_unit}': {exc}",
                review_required=True,
            )

        if rec_conv.normalized_unit != rule_conv.normalized_unit:
            return NotifiedPriceAuditResult(
                outcome="INSUFFICIENT_INFORMATION",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                jurisdiction=district,
                transaction_date=tx_iso,
                rule_id=rule.id,
                source_document=app_res.source_reference,
                explanation=(
                    f"Incompatible measurement dimensions: receipt uses '{rec_conv.normalized_unit}' "
                    f"while notified rule specifies '{rule_conv.normalized_unit}'."
                ),
                review_required=True,
            )

        receipt_per_unit_dec = Decimal(line_total_minor) / rec_conv.normalized_quantity
        rule_max_per_unit_dec = Decimal(rule.maximum_price_minor) / rule_conv.normalized_quantity

        receipt_unit_minor = int(receipt_per_unit_dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        rule_max_unit_minor = int(rule_max_per_unit_dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        unit_diff_dec = receipt_per_unit_dec - rule_max_per_unit_dec
        total_diff_minor = int(
            (unit_diff_dec * rec_conv.normalized_quantity).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )

        qty_str = str(rec_conv.normalized_quantity.normalize())
        if receipt_per_unit_dec > rule_max_per_unit_dec:
            return NotifiedPriceAuditResult(
                outcome="POTENTIAL_NOTIFIED_PRICE_VIOLATION",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                jurisdiction=rule.district,
                transaction_date=tx_iso,
                receipt_normalized_unit_price_minor=receipt_unit_minor,
                applicable_maximum_unit_price_minor=rule_max_unit_minor,
                comparison_unit=rec_conv.normalized_unit,
                purchased_quantity_in_rule_unit=qty_str,
                estimated_difference_minor=total_diff_minor,
                rule_id=rule.id,
                source_document=app_res.source_reference,
                effective_start=rule.effective_start.isoformat(),
                effective_end=rule.effective_end.isoformat() if rule.effective_end else None,
                explanation=(
                    f"Confirmed receipt price (PKR {minor_to_pkr_str(receipt_unit_minor)}/{rec_conv.normalized_unit}) "
                    f"exceeds the verified notified maximum (PKR {minor_to_pkr_str(rule_max_unit_minor)}/{rec_conv.normalized_unit}) "
                    f"for {rule.district} across {qty_str} {rec_conv.normalized_unit} "
                    f"(estimated difference: PKR {minor_to_pkr_str(total_diff_minor)}). "
                    "This is a potential discrepancy requiring verification of exact grade/brand exemptions and is not a final legal determination."
                ),
                applicability_notes=app_res.applicability_evidence,
                review_required=True,
            )

        return NotifiedPriceAuditResult(
            outcome="WITHIN_NOTIFIED_LIMIT",
            receipt_item_id=receipt_item_id,
            product_name=product_name,
            canonical_product_id=canonical_product_id,
            jurisdiction=rule.district,
            transaction_date=tx_iso,
            receipt_normalized_unit_price_minor=receipt_unit_minor,
            applicable_maximum_unit_price_minor=rule_max_unit_minor,
            comparison_unit=rec_conv.normalized_unit,
            purchased_quantity_in_rule_unit=qty_str,
            estimated_difference_minor=0,
            rule_id=rule.id,
            source_document=app_res.source_reference,
            effective_start=rule.effective_start.isoformat(),
            effective_end=rule.effective_end.isoformat() if rule.effective_end else None,
            explanation=(
                f"Confirmed receipt price (PKR {minor_to_pkr_str(receipt_unit_minor)}/{rec_conv.normalized_unit}) "
                f"is within the verified notified maximum (PKR {minor_to_pkr_str(rule_max_unit_minor)}/{rec_conv.normalized_unit}) "
                f"for {rule.district}."
            ),
            applicability_notes=app_res.applicability_evidence,
            review_required=False,
        )
