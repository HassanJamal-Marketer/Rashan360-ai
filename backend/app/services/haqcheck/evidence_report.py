"""Structured Consumer Evidence Report builder for HaqCheck 2.0.

Rules:
- Strictly separates:
  1. Verified arithmetic discrepancies (Layer 1)
  2. Potential shelf-to-checkout price discrepancies (Layer 2)
  3. Potential notified-price violations (Layer 3)
  4. Statistical PBS market differences (separate benchmark)
  5. Unverified or incomplete findings
- NEVER sums overlapping categories into a single misleading "total overcharging" figure.
- NEVER invents an overall trust score.
- Produces both structured JSON and clean printable/copyable plain text.
"""

from __future__ import annotations

from typing import Any

from app.utils.finance import minor_to_pkr_str

AGGREGATION_POLICY = (
    "Findings across Layer 1 (arithmetic), Layer 2 (shelf price), Layer 3 (notified maximum), "
    "and PBS statistical benchmarks may overlap and carry distinct evidentiary meanings. "
    "Rashan360 NEVER sums them into a single 'total overcharging' figure and NEVER assigns a synthetic trust score."
)


def build_consumer_evidence_report(
    *,
    receipt_summary: dict[str, Any],
    confirmed_items: list[dict[str, Any]],
    arithmetic_audit: dict[str, Any],
    shelf_comparisons: list[dict[str, Any]],
    notified_comparisons: list[dict[str, Any]],
    pbs_benchmarks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble the grounded 9-section consumer evidence report."""
    verified_arithmetic_discrepancies = [
        f
        for f in arithmetic_audit.get("findings", [])
        if f.get("finding_type")
        in {
            "LINE_TOTAL_DISCREPANCY",
            "SUBTOTAL_DISCREPANCY",
            "DISCOUNT_DISCREPANCY",
            "TAX_CALCULATION_DISCREPANCY",
            "GRAND_TOTAL_DISCREPANCY",
            "UNEXPLAINED_CHARGE",
        }
    ]
    potential_shelf_discrepancies = [
        s for s in shelf_comparisons if s.get("outcome") == "POTENTIAL_SHELF_PRICE_DISCREPANCY"
    ]
    potential_notified_violations = [
        n for n in notified_comparisons if n.get("outcome") == "POTENTIAL_NOTIFIED_PRICE_VIOLATION"
    ]
    statistical_differences = [
        p
        for p in pbs_benchmarks
        if p.get("classification")
        in {"ABOVE_SURVEYED_RANGE", "ABOVE_PBS_AVERAGE", "WITHIN_SURVEYED_RANGE", "BELOW_SURVEYED_RANGE", "BELOW_PBS_AVERAGE"}
    ]

    unresolved_uncertainties: list[str] = []
    for f in arithmetic_audit.get("findings", []):
        if f.get("finding_type") in {"POTENTIAL_DUPLICATE_CHARGE", "INSUFFICIENT_INFORMATION"}:
            unresolved_uncertainties.append(str(f.get("explanation", "")))
    for s in shelf_comparisons:
        if s.get("outcome") == "INSUFFICIENT_EVIDENCE":
            unresolved_uncertainties.extend(s.get("blocking_reasons", []))
    for n in notified_comparisons:
        if n.get("outcome") in {"INSUFFICIENT_INFORMATION", "CONFLICTING_RULES", "UNVERIFIED_RULE"}:
            unresolved_uncertainties.append(str(n.get("explanation", "")))

    source_references: list[dict[str, Any]] = []
    for n in notified_comparisons:
        if n.get("source_document"):
            source_references.append(
                {
                    "layer": "official_notified_price",
                    "source_document": n["source_document"],
                    "jurisdiction": n.get("jurisdiction"),
                    "effective_start": n.get("effective_start"),
                    "effective_end": n.get("effective_end"),
                }
            )
    for p in pbs_benchmarks:
        if p.get("source_observation_ids"):
            source_references.append(
                {
                    "layer": "pbs_statistical_benchmark",
                    "source": "Pakistan Bureau of Statistics (PBS) Weekly SPI",
                    "city_id": p.get("city_id"),
                    "observation_date": p.get("observation_date"),
                    "observation_ids": p.get("source_observation_ids"),
                }
            )

    recommended_next_steps: list[str] = []
    if verified_arithmetic_discrepancies:
        recommended_next_steps.append(
            "Show the itemized arithmetic breakdown to the store cashier or manager to request a billing correction."
        )
    if potential_shelf_discrepancies:
        recommended_next_steps.append(
            "Share your confirmed shelf-label photograph and receipt with store customer service to verify whether a promotional or shelf tag update was missed."
        )
    if potential_notified_violations:
        recommended_next_steps.append(
            "Verify exact product grade/brand applicability against the referenced district price notification before raising a formal inquiry."
        )
    if not recommended_next_steps:
        recommended_next_steps.append(
            "No verified billing discrepancy was detected. You may optionally record this receipt as a confirmed household purchase."
        )

    printable_lines = [
        "=== RASHAN360 AI — HAQCHECK 2.0 CONSUMER EVIDENCE REPORT ===",
        f"Merchant: {receipt_summary.get('store_label', 'Unknown')}",
        f"Branch: {receipt_summary.get('merchant_branch') or 'Not specified'}",
        f"City: {receipt_summary.get('city_id', 'Unknown')}",
        f"Receipt Date: {receipt_summary.get('receipt_date', 'Unknown')}",
        f"Printed Grand Total: PKR {receipt_summary.get('grand_total_pkr', '0.00')}",
        "",
        "--- LAYER 1: ARITHMETIC AUDIT ---",
        f"Status: {arithmetic_audit.get('status')}",
        f"Expected Subtotal: PKR {arithmetic_audit.get('expected_subtotal_pkr', '0.00')}",
        f"Expected Grand Total: PKR {arithmetic_audit.get('expected_grand_total_pkr') or 'N/A'}",
    ]
    for f in arithmetic_audit.get("findings", []):
        printable_lines.append(f"  - [{f.get('finding_type')}] {f.get('explanation')}")

    printable_lines.append("")
    printable_lines.append("--- LAYER 2: SHELF-TO-CHECKOUT COMPARISON ---")
    if not shelf_comparisons:
        printable_lines.append("  No shelf-label photograph has been attached for comparison.")
    else:
        for s in shelf_comparisons:
            printable_lines.append(f"  - [{s.get('outcome')}] {s.get('explanation')}")

    printable_lines.append("")
    printable_lines.append("--- LAYER 3: VERIFIED NOTIFIED-PRICE CHECK ---")
    if not notified_comparisons:
        printable_lines.append("  No items evaluated against official notifications.")
    else:
        for n in notified_comparisons:
            printable_lines.append(f"  - [{n.get('outcome')}] {n.get('product_name')}: {n.get('explanation')}")

    printable_lines.append("")
    printable_lines.append("--- SEPARATE STATISTICAL MARKET BENCHMARK (PBS — NOT A LEGAL CAP) ---")
    if not pbs_benchmarks:
        printable_lines.append("  No PBS statistical benchmark available.")
    else:
        for p in pbs_benchmarks:
            printable_lines.append(f"  - [{p.get('classification')}] {p.get('product_name')}: {p.get('explanation')}")

    printable_lines.append("")
    printable_lines.append(f"Aggregation Policy: {AGGREGATION_POLICY}")

    return {
        "report_version": "haqcheck-report-v2.0",
        "receipt_summary": receipt_summary,
        "confirmed_items": confirmed_items,
        "layer_1_arithmetic": arithmetic_audit,
        "layer_2_shelf_price": shelf_comparisons,
        "layer_3_notified_price": notified_comparisons,
        "separate_pbs_benchmark": {
            "label": "Statistical market benchmark",
            "legal_status": "NOT_A_LEGAL_MAXIMUM",
            "items": pbs_benchmarks,
        },
        "categorized_findings": {
            "verified_arithmetic_discrepancies": verified_arithmetic_discrepancies,
            "potential_shelf_price_discrepancies": potential_shelf_discrepancies,
            "potential_notified_price_violations": potential_notified_violations,
            "statistical_market_differences": statistical_differences,
            "unverified_or_incomplete": unresolved_uncertainties,
        },
        "aggregation_policy": AGGREGATION_POLICY,
        "source_references": source_references,
        "unresolved_uncertainties": unresolved_uncertainties,
        "recommended_next_steps": recommended_next_steps,
        "printable_text": "\n".join(printable_lines),
    }


def format_receipt_summary(
    *,
    receipt_id: str,
    store_label: str,
    merchant_branch: str | None,
    city_id: str,
    receipt_date: str,
    receipt_reference: str | None,
    currency: str,
    subtotal_minor: int,
    discount_total_minor: int,
    tax_total_minor: int,
    additional_charges_minor: int,
    grand_total_minor: int,
    lifecycle_status: str,
    item_count: int,
) -> dict[str, Any]:
    return {
        "receipt_id": receipt_id,
        "store_label": store_label,
        "merchant_branch": merchant_branch,
        "city_id": city_id,
        "receipt_date": receipt_date,
        "receipt_reference": receipt_reference,
        "currency": currency,
        "subtotal_minor": subtotal_minor,
        "subtotal_pkr": minor_to_pkr_str(subtotal_minor),
        "discount_total_minor": discount_total_minor,
        "discount_total_pkr": minor_to_pkr_str(discount_total_minor),
        "tax_total_minor": tax_total_minor,
        "tax_total_pkr": minor_to_pkr_str(tax_total_minor),
        "additional_charges_minor": additional_charges_minor,
        "additional_charges_pkr": minor_to_pkr_str(additional_charges_minor),
        "grand_total_minor": grand_total_minor,
        "grand_total_pkr": minor_to_pkr_str(grand_total_minor),
        "lifecycle_status": lifecycle_status,
        "item_count": item_count,
    }
