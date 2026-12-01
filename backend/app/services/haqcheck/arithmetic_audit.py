"""Layer 1: Deterministic integer-paisa arithmetic and transaction integrity audit.

Rules:
- Exact Decimal quantity x integer-paisa unit price with ROUND_HALF_UP.
- Never assume tax rates; never double-count tax-inclusive prices.
- Return INSUFFICIENT_INFORMATION when tax or price basis is ambiguous.
- Flag identical lines as POTENTIAL_DUPLICATE_CHARGE for human review (not proof of duplicate charging).
- Never sum overlapping findings (e.g., line-total error + grand-total error) as independent losses.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from app.utils.finance import minor_to_pkr_str

ArithmeticFindingCode = Literal[
    "ARITHMETIC_MATCH",
    "LINE_TOTAL_DISCREPANCY",
    "SUBTOTAL_DISCREPANCY",
    "DISCOUNT_DISCREPANCY",
    "TAX_CALCULATION_DISCREPANCY",
    "GRAND_TOTAL_DISCREPANCY",
    "POTENTIAL_DUPLICATE_CHARGE",
    "UNEXPLAINED_CHARGE",
    "INSUFFICIENT_INFORMATION",
]


@dataclass(frozen=True)
class ArithmeticLineInput:
    item_id: str | None
    line_number: int
    original_product_name: str
    quantity: Decimal
    unit: str
    unit_price_minor: int
    printed_line_total_minor: int
    line_discount_minor: int = 0
    line_tax_minor: int = 0
    price_basis: str = "UNIT_PRICE_AND_TOTAL"


@dataclass(frozen=True)
class ArithmeticReceiptInput:
    items: list[ArithmeticLineInput]
    printed_subtotal_minor: int | None
    printed_discount_minor: int = 0
    printed_tax_minor: int = 0
    printed_additional_charges_minor: int = 0
    printed_grand_total_minor: int = 0
    tax_basis: Literal["exclusive", "inclusive", "unknown"] = "exclusive"


@dataclass(frozen=True)
class ArithmeticFinding:
    finding_type: ArithmeticFindingCode
    affected_line_numbers: list[int]
    affected_item_ids: list[str]
    printed_amount_minor: int | None
    calculated_amount_minor: int | None
    difference_minor: int | None
    explanation: str
    supporting_evidence: list[str] = field(default_factory=list)
    review_required: bool = True
    overlaps_with: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "finding_type": self.finding_type,
            "affected_line_numbers": self.affected_line_numbers,
            "affected_item_ids": self.affected_item_ids,
            "printed_amount_minor": self.printed_amount_minor,
            "printed_amount_pkr": (
                minor_to_pkr_str(self.printed_amount_minor)
                if self.printed_amount_minor is not None
                else None
            ),
            "calculated_amount_minor": self.calculated_amount_minor,
            "calculated_amount_pkr": (
                minor_to_pkr_str(self.calculated_amount_minor)
                if self.calculated_amount_minor is not None
                else None
            ),
            "difference_minor": self.difference_minor,
            "difference_pkr": (
                minor_to_pkr_str(self.difference_minor)
                if self.difference_minor is not None
                else None
            ),
            "explanation": self.explanation,
            "supporting_evidence": self.supporting_evidence,
            "review_required": self.review_required,
            "overlaps_with": self.overlaps_with,
        }


@dataclass(frozen=True)
class ArithmeticAuditResult:
    status: Literal["ARITHMETIC_MATCH", "DISCREPANCY_DETECTED", "REVIEW_REQUIRED", "INSUFFICIENT_INFORMATION"]
    expected_subtotal_minor: int
    printed_subtotal_minor: int | None
    confirmed_discount_minor: int
    confirmed_tax_minor: int
    confirmed_additional_charges_minor: int
    expected_grand_total_minor: int | None
    printed_grand_total_minor: int
    grand_total_difference_minor: int | None
    tax_basis: str
    rounding_rule: str
    findings: list[ArithmeticFinding]
    aggregation_note: str

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "expected_subtotal_minor": self.expected_subtotal_minor,
            "expected_subtotal_pkr": minor_to_pkr_str(self.expected_subtotal_minor),
            "printed_subtotal_minor": self.printed_subtotal_minor,
            "printed_subtotal_pkr": (
                minor_to_pkr_str(self.printed_subtotal_minor)
                if self.printed_subtotal_minor is not None
                else None
            ),
            "confirmed_discount_minor": self.confirmed_discount_minor,
            "confirmed_discount_pkr": minor_to_pkr_str(self.confirmed_discount_minor),
            "confirmed_tax_minor": self.confirmed_tax_minor,
            "confirmed_tax_pkr": minor_to_pkr_str(self.confirmed_tax_minor),
            "confirmed_additional_charges_minor": self.confirmed_additional_charges_minor,
            "confirmed_additional_charges_pkr": minor_to_pkr_str(self.confirmed_additional_charges_minor),
            "expected_grand_total_minor": self.expected_grand_total_minor,
            "expected_grand_total_pkr": (
                minor_to_pkr_str(self.expected_grand_total_minor)
                if self.expected_grand_total_minor is not None
                else None
            ),
            "printed_grand_total_minor": self.printed_grand_total_minor,
            "printed_grand_total_pkr": minor_to_pkr_str(self.printed_grand_total_minor),
            "grand_total_difference_minor": self.grand_total_difference_minor,
            "grand_total_difference_pkr": (
                minor_to_pkr_str(self.grand_total_difference_minor)
                if self.grand_total_difference_minor is not None
                else None
            ),
            "tax_basis": self.tax_basis,
            "rounding_rule": self.rounding_rule,
            "findings": [f.to_dict() for f in self.findings],
            "aggregation_note": self.aggregation_note,
        }


def _round_minor(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def run_arithmetic_audit(receipt: ArithmeticReceiptInput) -> ArithmeticAuditResult:
    """Execute deterministic Layer 1 arithmetic verification on a confirmed receipt."""
    findings: list[ArithmeticFinding] = []
    rounding_rule = "Decimal ROUND_HALF_UP to nearest integer paisa (1 PKR = 100 paisa)."

    if not receipt.items:
        findings.append(
            ArithmeticFinding(
                finding_type="INSUFFICIENT_INFORMATION",
                affected_line_numbers=[],
                affected_item_ids=[],
                printed_amount_minor=receipt.printed_grand_total_minor,
                calculated_amount_minor=None,
                difference_minor=None,
                explanation="No receipt line items were confirmed; arithmetic verification requires at least one confirmed item.",
                supporting_evidence=["Receipt has 0 confirmed line items."],
                review_required=True,
            )
        )
        return ArithmeticAuditResult(
            status="INSUFFICIENT_INFORMATION",
            expected_subtotal_minor=0,
            printed_subtotal_minor=receipt.printed_subtotal_minor,
            confirmed_discount_minor=receipt.printed_discount_minor,
            confirmed_tax_minor=receipt.printed_tax_minor,
            confirmed_additional_charges_minor=receipt.printed_additional_charges_minor,
            expected_grand_total_minor=None,
            printed_grand_total_minor=receipt.printed_grand_total_minor,
            grand_total_difference_minor=None,
            tax_basis=receipt.tax_basis,
            rounding_rule=rounding_rule,
            findings=findings,
            aggregation_note="Findings are listed independently and are not summed across overlapping layers.",
        )

    expected_subtotal_minor = 0
    printed_lines_sum_minor = 0
    sum_line_discounts_minor = 0
    sum_line_taxes_minor = 0
    has_line_discrepancy = False
    ambiguous_basis = False

    duplicate_buckets: dict[tuple[str, str, str, int], list[ArithmeticLineInput]] = defaultdict(list)

    for item in receipt.items:
        printed_lines_sum_minor += item.printed_line_total_minor
        sum_line_discounts_minor += item.line_discount_minor
        sum_line_taxes_minor += item.line_tax_minor

        if item.price_basis in {"AMBIGUOUS", "UNKNOWN"} and item.unit_price_minor == 0:
            ambiguous_basis = True
            findings.append(
                ArithmeticFinding(
                    finding_type="INSUFFICIENT_INFORMATION",
                    affected_line_numbers=[item.line_number],
                    affected_item_ids=[item.item_id] if item.item_id else [],
                    printed_amount_minor=item.printed_line_total_minor,
                    calculated_amount_minor=None,
                    difference_minor=None,
                    explanation=(
                        f"Line {item.line_number} ('{item.original_product_name}') has an ambiguous price basis; "
                        "please clarify unit price vs. line total."
                    ),
                    supporting_evidence=[f"price_basis={item.price_basis}"],
                    review_required=True,
                )
            )
            expected_subtotal_minor += item.printed_line_total_minor
        else:
            expected_line_minor = _round_minor(Decimal(item.quantity) * Decimal(item.unit_price_minor))
            expected_subtotal_minor += expected_line_minor
            if expected_line_minor != item.printed_line_total_minor:
                has_line_discrepancy = True
                diff = item.printed_line_total_minor - expected_line_minor
                findings.append(
                    ArithmeticFinding(
                        finding_type="LINE_TOTAL_DISCREPANCY",
                        affected_line_numbers=[item.line_number],
                        affected_item_ids=[item.item_id] if item.item_id else [],
                        printed_amount_minor=item.printed_line_total_minor,
                        calculated_amount_minor=expected_line_minor,
                        difference_minor=diff,
                        explanation=(
                            f"Line {item.line_number} ('{item.original_product_name}'): "
                            f"{item.quantity.normalize()} {item.unit} x PKR {minor_to_pkr_str(item.unit_price_minor)} "
                            f"= PKR {minor_to_pkr_str(expected_line_minor)}, but printed line total is "
                            f"PKR {minor_to_pkr_str(item.printed_line_total_minor)}."
                        ),
                        supporting_evidence=[
                            f"quantity={item.quantity.normalize()} {item.unit}",
                            f"unit_price=PKR {minor_to_pkr_str(item.unit_price_minor)}",
                            f"expected_line=PKR {minor_to_pkr_str(expected_line_minor)}",
                            f"printed_line=PKR {minor_to_pkr_str(item.printed_line_total_minor)}",
                        ],
                        review_required=True,
                    )
                )

        dup_key = (
            item.original_product_name.strip().lower(),
            str(Decimal(item.quantity).normalize()),
            item.unit.strip().lower(),
            item.unit_price_minor,
        )
        duplicate_buckets[dup_key].append(item)

    # Potential duplicate line detection (requires user review — never proof of duplicate charging)
    for _, group in duplicate_buckets.items():
        if len(group) > 1:
            line_nums = [g.line_number for g in group]
            item_ids = [g.item_id for g in group if g.item_id]
            extra_charge_minor = sum(g.printed_line_total_minor for g in group[1:])
            findings.append(
                ArithmeticFinding(
                    finding_type="POTENTIAL_DUPLICATE_CHARGE",
                    affected_line_numbers=line_nums,
                    affected_item_ids=item_ids,
                    printed_amount_minor=sum(g.printed_line_total_minor for g in group),
                    calculated_amount_minor=group[0].printed_line_total_minor,
                    difference_minor=extra_charge_minor,
                    explanation=(
                        f"Identical product lines found on lines {line_nums} for '{group[0].original_product_name}'. "
                        "Identical lines are NOT proof of duplicate charging (you may have bought two separate units); "
                        "please verify against your physical basket."
                    ),
                    supporting_evidence=[
                        f"Occurrences: {len(group)} identical lines of {group[0].quantity.normalize()} {group[0].unit} "
                        f"@ PKR {minor_to_pkr_str(group[0].unit_price_minor)}"
                    ],
                    review_required=True,
                )
            )

    # Check printed subtotal if provided
    if (
        receipt.printed_subtotal_minor is not None
        and receipt.printed_subtotal_minor != expected_subtotal_minor
    ):
        diff = receipt.printed_subtotal_minor - expected_subtotal_minor
        findings.append(
            ArithmeticFinding(
                finding_type="SUBTOTAL_DISCREPANCY",
                affected_line_numbers=[i.line_number for i in receipt.items],
                affected_item_ids=[i.item_id for i in receipt.items if i.item_id],
                printed_amount_minor=receipt.printed_subtotal_minor,
                calculated_amount_minor=expected_subtotal_minor,
                difference_minor=diff,
                explanation=(
                    f"Printed subtotal (PKR {minor_to_pkr_str(receipt.printed_subtotal_minor)}) differs from "
                    f"sum of calculated line totals (PKR {minor_to_pkr_str(expected_subtotal_minor)}) "
                    f"by PKR {minor_to_pkr_str(diff)}."
                ),
                supporting_evidence=[
                    f"sum_of_printed_lines=PKR {minor_to_pkr_str(printed_lines_sum_minor)}",
                    f"sum_of_expected_lines=PKR {minor_to_pkr_str(expected_subtotal_minor)}",
                ],
                review_required=True,
                overlaps_with=["LINE_TOTAL_DISCREPANCY"] if has_line_discrepancy else [],
            )
        )

    # Check discount consistency if both line discounts and receipt discount are present
    effective_discount_minor = receipt.printed_discount_minor or sum_line_discounts_minor
    if (
        receipt.printed_discount_minor > 0
        and sum_line_discounts_minor > 0
        and receipt.printed_discount_minor != sum_line_discounts_minor
    ):
        findings.append(
            ArithmeticFinding(
                finding_type="DISCOUNT_DISCREPANCY",
                affected_line_numbers=[i.line_number for i in receipt.items if i.line_discount_minor > 0],
                affected_item_ids=[i.item_id for i in receipt.items if i.line_discount_minor > 0 and i.item_id],
                printed_amount_minor=receipt.printed_discount_minor,
                calculated_amount_minor=sum_line_discounts_minor,
                difference_minor=receipt.printed_discount_minor - sum_line_discounts_minor,
                explanation=(
                    f"Receipt-level discount (PKR {minor_to_pkr_str(receipt.printed_discount_minor)}) differs from "
                    f"sum of line discounts (PKR {minor_to_pkr_str(sum_line_discounts_minor)}). Please verify whether "
                    "an additional basket-level discount was applied."
                ),
                supporting_evidence=[
                    f"printed_discount=PKR {minor_to_pkr_str(receipt.printed_discount_minor)}",
                    f"sum_line_discounts=PKR {minor_to_pkr_str(sum_line_discounts_minor)}",
                ],
                review_required=True,
            )
        )

    # Check tax basis ambiguity
    effective_tax_minor = receipt.printed_tax_minor or sum_line_taxes_minor
    if receipt.tax_basis == "unknown" and effective_tax_minor > 0:
        findings.append(
            ArithmeticFinding(
                finding_type="INSUFFICIENT_INFORMATION",
                affected_line_numbers=[],
                affected_item_ids=[],
                printed_amount_minor=effective_tax_minor,
                calculated_amount_minor=None,
                difference_minor=None,
                explanation=(
                    "Receipt tax basis (tax-inclusive vs. tax-exclusive) is unclear while a tax amount "
                    f"(PKR {minor_to_pkr_str(effective_tax_minor)}) is printed. Confirm whether item prices "
                    "already include tax before verifying the grand total."
                ),
                supporting_evidence=["tax_basis=unknown"],
                review_required=True,
            )
        )
        return ArithmeticAuditResult(
            status="INSUFFICIENT_INFORMATION",
            expected_subtotal_minor=expected_subtotal_minor,
            printed_subtotal_minor=receipt.printed_subtotal_minor,
            confirmed_discount_minor=effective_discount_minor,
            confirmed_tax_minor=effective_tax_minor,
            confirmed_additional_charges_minor=receipt.printed_additional_charges_minor,
            expected_grand_total_minor=None,
            printed_grand_total_minor=receipt.printed_grand_total_minor,
            grand_total_difference_minor=None,
            tax_basis=receipt.tax_basis,
            rounding_rule=rounding_rule,
            findings=findings,
            aggregation_note="Grand total verification paused until tax basis (inclusive vs. exclusive) is confirmed.",
        )

    if (
        receipt.printed_tax_minor > 0
        and sum_line_taxes_minor > 0
        and receipt.printed_tax_minor != sum_line_taxes_minor
    ):
        findings.append(
            ArithmeticFinding(
                finding_type="TAX_CALCULATION_DISCREPANCY",
                affected_line_numbers=[i.line_number for i in receipt.items if i.line_tax_minor > 0],
                affected_item_ids=[i.item_id for i in receipt.items if i.line_tax_minor > 0 and i.item_id],
                printed_amount_minor=receipt.printed_tax_minor,
                calculated_amount_minor=sum_line_taxes_minor,
                difference_minor=receipt.printed_tax_minor - sum_line_taxes_minor,
                explanation=(
                    f"Receipt-level tax (PKR {minor_to_pkr_str(receipt.printed_tax_minor)}) differs from "
                    f"sum of line taxes (PKR {minor_to_pkr_str(sum_line_taxes_minor)})."
                ),
                supporting_evidence=[
                    f"printed_tax=PKR {minor_to_pkr_str(receipt.printed_tax_minor)}",
                    f"sum_line_taxes=PKR {minor_to_pkr_str(sum_line_taxes_minor)}",
                ],
                review_required=True,
            )
        )

    # Calculate expected grand total without double-counting tax-inclusive prices
    if receipt.tax_basis == "inclusive":
        expected_grand_total_minor = (
            expected_subtotal_minor
            - effective_discount_minor
            + receipt.printed_additional_charges_minor
        )
    else:
        expected_grand_total_minor = (
            expected_subtotal_minor
            - effective_discount_minor
            + effective_tax_minor
            + receipt.printed_additional_charges_minor
        )

    grand_diff_minor = receipt.printed_grand_total_minor - expected_grand_total_minor
    if grand_diff_minor != 0:
        overlaps: list[str] = []
        if has_line_discrepancy:
            overlaps.append("LINE_TOTAL_DISCREPANCY")
        if any(f.finding_type == "SUBTOTAL_DISCREPANCY" for f in findings):
            overlaps.append("SUBTOTAL_DISCREPANCY")

        findings.append(
            ArithmeticFinding(
                finding_type="GRAND_TOTAL_DISCREPANCY",
                affected_line_numbers=[],
                affected_item_ids=[],
                printed_amount_minor=receipt.printed_grand_total_minor,
                calculated_amount_minor=expected_grand_total_minor,
                difference_minor=grand_diff_minor,
                explanation=(
                    f"Printed grand total (PKR {minor_to_pkr_str(receipt.printed_grand_total_minor)}) differs from "
                    f"expected grand total (PKR {minor_to_pkr_str(expected_grand_total_minor)}) "
                    f"by PKR {minor_to_pkr_str(grand_diff_minor)}."
                ),
                supporting_evidence=[
                    f"expected_subtotal=PKR {minor_to_pkr_str(expected_subtotal_minor)}",
                    f"confirmed_discount=PKR {minor_to_pkr_str(effective_discount_minor)}",
                    f"confirmed_tax=PKR {minor_to_pkr_str(effective_tax_minor)} (basis={receipt.tax_basis})",
                    f"confirmed_additional_charges=PKR {minor_to_pkr_str(receipt.printed_additional_charges_minor)}",
                ],
                review_required=True,
                overlaps_with=overlaps,
            )
        )

    if not findings:
        findings.append(
            ArithmeticFinding(
                finding_type="ARITHMETIC_MATCH",
                affected_line_numbers=[],
                affected_item_ids=[],
                printed_amount_minor=receipt.printed_grand_total_minor,
                calculated_amount_minor=expected_grand_total_minor,
                difference_minor=0,
                explanation=(
                    f"All {len(receipt.items)} line items, discounts, taxes, and additional charges match the "
                    f"printed grand total of PKR {minor_to_pkr_str(receipt.printed_grand_total_minor)}."
                ),
                supporting_evidence=[f"rounding_rule={rounding_rule}"],
                review_required=False,
            )
        )
        overall_status: Literal[
            "ARITHMETIC_MATCH", "DISCREPANCY_DETECTED", "REVIEW_REQUIRED", "INSUFFICIENT_INFORMATION"
        ] = "ARITHMETIC_MATCH"
    elif any(
        f.finding_type
        in {
            "LINE_TOTAL_DISCREPANCY",
            "SUBTOTAL_DISCREPANCY",
            "GRAND_TOTAL_DISCREPANCY",
            "DISCOUNT_DISCREPANCY",
            "TAX_CALCULATION_DISCREPANCY",
            "UNEXPLAINED_CHARGE",
        }
        for f in findings
    ):
        overall_status = "DISCREPANCY_DETECTED"
    elif ambiguous_basis:
        overall_status = "INSUFFICIENT_INFORMATION"
    else:
        overall_status = "REVIEW_REQUIRED"

    return ArithmeticAuditResult(
        status=overall_status,
        expected_subtotal_minor=expected_subtotal_minor,
        printed_subtotal_minor=receipt.printed_subtotal_minor,
        confirmed_discount_minor=effective_discount_minor,
        confirmed_tax_minor=effective_tax_minor,
        confirmed_additional_charges_minor=receipt.printed_additional_charges_minor,
        expected_grand_total_minor=expected_grand_total_minor,
        printed_grand_total_minor=receipt.printed_grand_total_minor,
        grand_total_difference_minor=grand_diff_minor,
        tax_basis=receipt.tax_basis,
        rounding_rule=rounding_rule,
        findings=findings,
        aggregation_note=(
            "Arithmetic findings are reported independently and NEVER summed across overlapping line/subtotal/grand-total "
            "errors or combined with shelf-price or notified-price differences."
        ),
    )
