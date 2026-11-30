"""Conservative deterministic Kiryana quotation text parser, validity evaluator, and Phase 8 extraction interface."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.unit_converter import UnitConversionError, UnitConverter
from app.utils.finance import compute_normalized_unit_price, pkr_to_minor

PRICE_BASIS_VALUES = frozenset({"TOTAL_FOR_QUANTITY", "PRICE_PER_UNIT", "UNKNOWN"})

PER_UNIT_RE = re.compile(r"(?:per\s+|/\s*|@\s*)(kg|g|gm|l|ltr|litre|liter|dozen|dz|unit|pc|pcs|egg)\b", re.I)
EXPLICIT_SEP_PRICE_RE = re.compile(
    r"(?:[-:=–—]|rs\.?|pkr)\s*(?:rs\.?|pkr)?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*$",
    re.I,
)
TRAILING_NUMBER_RE = re.compile(r"\b(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*$")
QTY_UNIT_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(kg|kgs|kilo|g|gm|gms|gram|grams|l|ltr|ltrs|litre|litres|liter|liters|ml|dozen|dz|darjan|units?|pcs?|eggs?)\b",
    re.I,
)


@dataclass(frozen=True)
class ParsedQuotationCandidate:
    original_line: str
    product_name: str
    quantity: Decimal | None
    unit: str | None
    quoted_price_pkr: Decimal | None
    price_basis: str  # TOTAL_FOR_QUANTITY | PRICE_PER_UNIT | UNKNOWN
    canonical_product_id: str | None
    canonical_product_name: str | None
    match_classification: str
    normalized_quantity: Decimal | None
    normalized_unit: str | None
    normalized_unit_price: Decimal | None
    missing_fields: list[str] = field(default_factory=list)
    needs_clarification: bool = False
    clarification_reason: str | None = None


def compute_quotation_item_math(
    *,
    quantity: Decimal,
    unit: str,
    quoted_price_minor: int,
    price_basis: str,
) -> tuple[Decimal | None, str | None, Decimal | None, int]:
    """Return (normalized_qty, normalized_unit, normalized_unit_price, line_total_minor).

    - If price_basis == 'TOTAL_FOR_QUANTITY': line_total_minor = quoted_price_minor;
      normalized_unit_price = quoted_price_minor / normalized_qty.
    - If price_basis == 'PRICE_PER_UNIT': quoted_price_minor is per 1 of `unit`;
      line_total_minor = round(quoted_price_minor * quantity);
      normalized_unit_price = line_total_minor / normalized_qty.
    - If price_basis == 'UNKNOWN': normalized_unit_price = None (cannot be used in comparisons).
    """
    converter = UnitConverter()
    conv = converter.to_canonical(quantity, unit)
    if price_basis == "UNKNOWN":
        return conv.normalized_quantity, conv.normalized_unit, None, 0

    if price_basis == "PRICE_PER_UNIT":
        line_total_minor = int((Decimal(quoted_price_minor) * quantity).quantize(Decimal("1")))
    else:
        line_total_minor = quoted_price_minor

    norm_unit_price = compute_normalized_unit_price(line_total_minor, conv.normalized_quantity)
    return conv.normalized_quantity, conv.normalized_unit, norm_unit_price, line_total_minor


def evaluate_quotation_validity(
    quotation_date: date,
    validity_end: date | None,
    *,
    reference_date: date | None = None,
) -> dict[str, str]:
    """Evaluate quotation freshness/validity without inventing an expiry date."""
    today = reference_date or date.today()
    if validity_end is not None:
        if today > validity_end:
            return {
                "validity_status": "expired_quotation",
                "label": "Expired quotation",
                "note": f"Expired on {validity_end.isoformat()}. Do not treat as a guaranteed current shop price.",
            }
        return {
            "validity_status": "recently_reported",
            "label": "Valid until " + validity_end.isoformat(),
            "note": "User-reported quotation within stated validity window (not a guaranteed current shop price).",
        }

    age_days = (today - quotation_date).days
    if age_days <= 3:
        return {
            "validity_status": "recently_reported",
            "label": "Recently reported (validity unknown)",
            "note": "No expiry date provided; reported within the last 3 days.",
        }
    if age_days <= 14:
        return {
            "validity_status": "older_quotation",
            "label": "Older quotation (validity unknown)",
            "note": f"Reported {age_days} days ago with no expiry date; shop rates may have changed.",
        }
    return {
        "validity_status": "validity_unknown",
        "label": "Validity unknown (stale)",
        "note": f"Reported {age_days} days ago with no expiry date.",
    }


class KiryanaQuotationTextParser:
    """Conservative deterministic parser for pasted Kiryana quotation lines."""

    def __init__(self) -> None:
        self.converter = UnitConverter()
        self.normalizer = ProductNormalizer(self.converter)
        self.matcher = ProductMatcher(self.normalizer)

    def parse_text(self, db: Session, text: str) -> list[ParsedQuotationCandidate]:
        candidates: list[ParsedQuotationCandidate] = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            candidates.append(self._parse_line(db, line))
        return candidates

    def _parse_line(self, db: Session, line: str) -> ParsedQuotationCandidate:
        missing: list[str] = []
        reasons: list[str] = []

        # 1. Detect explicit per-unit pricing vs explicit separator vs bare trailing number
        has_per_unit = bool(PER_UNIT_RE.search(line))
        cleaned_for_price = PER_UNIT_RE.sub("", line).strip()

        price_pkr: Decimal | None = None
        price_basis = "UNKNOWN"
        remainder = cleaned_for_price

        m_explicit = EXPLICIT_SEP_PRICE_RE.search(cleaned_for_price)
        if m_explicit:
            try:
                price_pkr = Decimal(m_explicit.group(1).replace(",", ""))
                remainder = cleaned_for_price[: m_explicit.start()].strip()
                price_basis = "PRICE_PER_UNIT" if has_per_unit else "TOTAL_FOR_QUANTITY"
            except InvalidOperation:
                price_pkr = None
        else:
            m_trail = TRAILING_NUMBER_RE.search(cleaned_for_price)
            if m_trail:
                try:
                    price_pkr = Decimal(m_trail.group(1).replace(",", ""))
                    remainder = cleaned_for_price[: m_trail.start()].strip()
                    if has_per_unit:
                        price_basis = "PRICE_PER_UNIT"
                    else:
                        # Bare number without separator like "Cheeni 2kg 170" -> check quantity below
                        price_basis = "UNKNOWN"
                except InvalidOperation:
                    price_pkr = None

        if price_pkr is None or price_pkr <= Decimal("0"):
            missing.append("quoted_price")
            reasons.append("Could not identify a valid positive price.")

        # 2. Extract quantity & unit from remainder
        qty: Decimal | None = None
        unit: str | None = None
        m_qty = QTY_UNIT_RE.search(remainder)
        if m_qty:
            try:
                qty = Decimal(m_qty.group(1))
                unit = m_qty.group(2).lower()
                if unit in {"kgs", "kilo"}:
                    unit = "kg"
                elif unit in {"gms", "gram", "grams", "gm"}:
                    unit = "g"
                elif unit in {"ltr", "ltrs", "litre", "litres", "liter", "liters"}:
                    unit = "L"
                elif unit in {"dz", "darjan"}:
                    unit = "dozen"
                elif unit in {"pc", "pcs", "units", "egg", "eggs"}:
                    unit = "unit"
                product_part = (remainder[: m_qty.start()] + " " + remainder[m_qty.end() :]).strip(" -:,")
            except InvalidOperation:
                product_part = remainder
        else:
            missing.append("quantity_and_unit")
            reasons.append("Missing package quantity or unit.")
            product_part = remainder.strip(" -:,")

        product_name = re.sub(r"\s+", " ", product_part).strip() or line

        # 3. Price basis ambiguity check:
        # If quantity != 1 and there was no explicit separator ("-", "Rs", "PKR", "/kg"), require clarification!
        if price_pkr is not None and qty is not None and price_basis == "UNKNOWN":
            if qty == Decimal("1"):
                price_basis = "TOTAL_FOR_QUANTITY"
            else:
                reasons.append(
                    f"Ambiguous price basis for '{line}': specify whether PKR {price_pkr} is total for {qty} {unit} or price per {unit}."
                )

        # 4. Canonical product matching
        match_res = self.matcher.match(db, product_name)
        canonical_id = match_res.candidate_product_ids[0] if match_res.candidate_product_ids else None
        canonical_name = None
        if canonical_id:
            from app.models.catalog import CanonicalProduct
            cp = db.get(CanonicalProduct, canonical_id)
            canonical_name = cp.canonical_name if cp else None
        match_cls = match_res.match_classification
        if match_cls not in {"EXACT_VARIANT", "COMPARABLE_COMMODITY"}:
            reasons.append(f"Product match '{match_cls}' requires user confirmation.")

        # 5. Normalized unit price (only if unambiguous and valid)
        norm_qty: Decimal | None = None
        norm_unit: str | None = None
        norm_unit_price: Decimal | None = None
        if qty is not None and unit is not None:
            try:
                if price_pkr is not None and price_pkr > Decimal("0"):
                    norm_qty, norm_unit, norm_unit_price, _ = compute_quotation_item_math(
                        quantity=qty,
                        unit=unit,
                        quoted_price_minor=pkr_to_minor(price_pkr),
                        price_basis=price_basis,
                    )
                else:
                    conv = self.converter.to_canonical(qty, unit)
                    norm_qty, norm_unit = conv.normalized_quantity, conv.normalized_unit
            except UnitConversionError as exc:
                missing.append("valid_unit")
                reasons.append(str(exc))

        needs_clarification = (
            bool(missing)
            or price_basis == "UNKNOWN"
            or match_cls not in {"EXACT_VARIANT", "COMPARABLE_COMMODITY"}
        )
        return ParsedQuotationCandidate(
            original_line=line,
            product_name=product_name,
            quantity=qty,
            unit=unit,
            quoted_price_pkr=price_pkr,
            price_basis=price_basis,
            canonical_product_id=canonical_id,
            canonical_product_name=canonical_name,
            match_classification=match_cls,
            normalized_quantity=norm_qty,
            normalized_unit=norm_unit,
            normalized_unit_price=norm_unit_price,
            missing_fields=missing,
            needs_clarification=needs_clarification,
            clarification_reason=" ".join(reasons) if reasons else None,
        )


class QuotationImageExtractor(ABC):
    """Reusable Phase 8/9 image extraction interface (no fake OCR in Phase 5)."""

    @abstractmethod
    def extract_from_image(self, image_bytes: bytes, mime_type: str) -> dict:
        """Extract candidate quotation items from an uploaded shop board or handwritten photo."""


class PendingPhase8QuotationExtractor(QuotationImageExtractor):
    """Honest placeholder until Gemini multimodal extraction is implemented in Phase 8/9."""

    def extract_from_image(self, image_bytes: bytes, mime_type: str) -> dict:
        return {
            "status": "pending_integration",
            "message": "Automated image/WhatsApp screenshot extraction is scheduled for Phase 8/9. Please enter or paste quotation lines for manual review.",
            "candidates": [],
        }
