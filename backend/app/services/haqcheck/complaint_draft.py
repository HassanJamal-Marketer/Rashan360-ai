"""Factual, neutral consumer complaint draft builder grounded strictly in confirmed evidence.

Rules:
- Uses confirmed receipt & audit evidence ONLY.
- Neutral, respectful language; never makes unsupported accusations of fraud or illegality.
- Never invents complaint reference numbers or unverified government hotline numbers/emails.
- Recommends contacting the retailer first for clarification where appropriate.
- NEVER submits complaints automatically (always submission_status='draft_only').
"""

from __future__ import annotations

from typing import Any


def generate_grounded_complaint_draft(
    *,
    evidence_report: dict[str, Any],
    language: str = "en",
    user_notes: str | None = None,
) -> dict[str, Any]:
    """Generate a factual, reviewable consumer inquiry / complaint draft."""
    summary = evidence_report.get("receipt_summary", {})
    categories = evidence_report.get("categorized_findings", {})

    merchant = summary.get("store_label", "the retailer")
    branch = summary.get("merchant_branch")
    city = summary.get("city_id", "")
    receipt_date = summary.get("receipt_date", "")
    receipt_ref = summary.get("receipt_reference")
    grand_total_pkr = summary.get("grand_total_pkr", "0.00")

    arith_findings: list[dict[str, Any]] = categories.get("verified_arithmetic_discrepancies", [])
    shelf_findings: list[dict[str, Any]] = categories.get("potential_shelf_price_discrepancies", [])
    notified_findings: list[dict[str, Any]] = categories.get("potential_notified_price_violations", [])

    location_line = f"{merchant} ({branch})" if branch else merchant
    if city:
        location_line = f"{location_line}, {city.title()}"

    bullet_lines: list[str] = []
    for f in arith_findings:
        bullet_lines.append(f"- Arithmetic discrepancy ({f.get('finding_type')}): {f.get('explanation')}")
    for s in shelf_findings:
        bullet_lines.append(f"- Potential shelf-to-checkout difference: {s.get('explanation')}")
    for n in notified_findings:
        src = n.get("source_document") or "verified district notification"
        bullet_lines.append(
            f"- Potential difference vs. verified notified maximum ({src}): {n.get('explanation')}"
        )

    has_actionable_evidence = bool(bullet_lines)

    if language == "ur":
        title = f"بل / قیمت کی وضاحت کی درخواست — {merchant} ({receipt_date})"
        intro = (
            f"محترم منیجر / متعلقہ افسر،\n\n"
            f"میں نے تاریخ {receipt_date} کو {location_line} سے خریداری کی (کل رقم: PKR {grand_total_pkr}"
            + (f"، رسید حوالہ: {receipt_ref}" if receipt_ref else "")
            + ")۔ تصدیق شدہ رسید کے مطابق درج ذیل نکات پر وضاحت درکار ہے:\n"
        )
        if has_actionable_evidence:
            body_points = "\n".join(bullet_lines)
        else:
            body_points = "- اس رسید میں کوئی تصدیق شدہ حسابی یا سرکاری قیمت کا فرق نہیں ملا۔ براہِ کرم بھیجنے سے پہلے اپنی تفصیلات شامل کریں۔"
        closing = (
            "\n\nبراہِ کرم اس بل کی جانچ کر کے وضاحت یا مناسب تصحیح فراہم کریں۔ "
            "یہ مسودہ صرف صارف کے جائزے کے لیے تیار کیا گیا ہے اور خودکار طور پر جمع نہیں کیا گیا۔"
        )
    else:
        title = f"Billing / Price Clarification Request — {merchant} ({receipt_date})"
        intro = (
            f"Dear Store Manager / Customer Service Team,\n\n"
            f"I made a grocery purchase at {location_line} on {receipt_date} "
            f"(printed receipt total: PKR {grand_total_pkr}"
            + (f", receipt reference: {receipt_ref}" if receipt_ref else "")
            + "). Based on my confirmed receipt review, I respectfully request clarification regarding the following item(s):\n"
        )
        if has_actionable_evidence:
            body_points = "\n".join(bullet_lines)
        else:
            body_points = (
                "- No verified arithmetic, shelf-price, or notified-price discrepancy was recorded in the audit. "
                "Please add any specific factual details before using this draft."
            )
        closing = (
            "\n\nRecommended first step: Please share this summary with the retailer's customer service desk for "
            "prompt billing clarification or adjustment before escalating further.\n\n"
            "Note: This draft was prepared strictly from user-confirmed evidence in Rashan360 AI. "
            "It has NOT been submitted automatically to any retailer or government authority."
        )

    if user_notes and user_notes.strip():
        closing = f"\nAdditional consumer note: {user_notes.strip()}\n" + closing

    draft_body = f"{intro}\n{body_points}{closing}"

    return {
        "draft_title": title,
        "draft_body": draft_body,
        "language": language,
        "submission_status": "draft_only",
        "auto_submitted": False,
        "grounded_finding_counts": {
            "arithmetic": len(arith_findings),
            "shelf_price": len(shelf_findings),
            "notified_price": len(notified_findings),
        },
        "disclaimer": (
            "Review and edit this draft carefully before deciding whether to share it. "
            "Rashan360 never submits complaints or sends messages automatically."
        ),
    }
