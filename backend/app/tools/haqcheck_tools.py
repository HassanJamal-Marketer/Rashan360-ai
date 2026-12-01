"""Group 5: Consumer Protection (HaqCheck 2.0) ADK tools.

Only audits user-confirmed receipts; never silently confirms unreviewed extractions,
never records purchases automatically, and never submits complaints automatically.
"""

from __future__ import annotations

from typing import Any, Callable

from sqlalchemy import select

from app.models.operations import Receipt
from app.services.haqcheck.receipt_service import (
    generate_evidence_report,
    prepare_complaint_draft,
    verify_confirmed_receipt,
)
from app.tools.context import ToolExecutionContext
from app.utils.finance import minor_to_pkr_str


def build_haqcheck_tools(ctx: ToolExecutionContext) -> list[Callable[..., dict[str, Any]]]:
    """Create session-scoped HaqCheck 2.0 consumer protection ADK tools."""

    def _resolve_receipt(receipt_id: str = "") -> Receipt | None:
        if receipt_id and receipt_id.strip():
            return ctx.db.scalar(
                select(Receipt).where(
                    Receipt.id == receipt_id.strip(),
                    Receipt.household_id == ctx.household_id,
                )
            )
        return ctx.db.scalar(
            select(Receipt)
            .where(Receipt.household_id == ctx.household_id)
            .order_by(Receipt.created_at.desc())
            .limit(1)
        )

    def get_confirmed_receipt_summary(receipt_id: str = "") -> dict[str, Any]:
        """Summarize the household's latest (or specified) receipt and whether it is confirmed for auditing."""

        def _run() -> dict[str, Any]:
            rec = _resolve_receipt(receipt_id)
            if rec is None:
                return {
                    "found": False,
                    "message": "No receipts found for your household. Upload or enter a receipt on the HaqCheck page.",
                }
            return {
                "found": True,
                "receipt_id": rec.id,
                "store_label": rec.store_label,
                "merchant_branch": rec.merchant_branch,
                "city_id": rec.city_id,
                "receipt_date": rec.receipt_date.isoformat(),
                "grand_total_pkr": minor_to_pkr_str(rec.grand_total_minor),
                "lifecycle_status": rec.lifecycle_status,
                "ready_for_audit": rec.lifecycle_status in {"CONFIRMED", "AUDITED"},
                "linked_purchase_id": rec.linked_purchase_id,
            }

        return ctx.execute_tracked(
            "get_confirmed_receipt_summary",
            _run,
            summary_builder=lambda r: (
                f"Loaded receipt summary for {r.get('store_label')} ({r.get('receipt_date')}, PKR {r.get('grand_total_pkr')}, status={r.get('lifecycle_status')})."
                if r.get("found")
                else "No household receipts found."
            ),
        )

    def verify_confirmed_receipt_tool(receipt_id: str = "") -> dict[str, Any]:
        """Run the deterministic 3-layer HaqCheck 2.0 audit and separate PBS statistical benchmark on a confirmed receipt. Never deducts budget or submits complaints."""

        def _run() -> dict[str, Any]:
            rec = _resolve_receipt(receipt_id)
            if rec is None:
                return {"found": False, "message": "No receipt found in your household."}
            if rec.lifecycle_status not in {"CONFIRMED", "AUDITED"}:
                return {
                    "found": True,
                    "receipt_id": rec.id,
                    "lifecycle_status": rec.lifecycle_status,
                    "requires_human_review": True,
                    "message": (
                        "This receipt has not been reviewed and confirmed by the user yet. "
                        "Please review and confirm it on /haqcheck before running the audit."
                    ),
                }
            res = verify_confirmed_receipt(ctx.db, household_id=ctx.household_id, receipt_id=rec.id)
            rep = res["report"]
            compact = {
                "audit_id": res["audit_id"],
                "receipt_id": rec.id,
                "store_label": rec.store_label,
                "receipt_date": rec.receipt_date.isoformat(),
                "layer_1_arithmetic": rep["layer_1_arithmetic"],
                "layer_2_shelf_price": rep["layer_2_shelf_price"],
                "layer_3_notified_price": rep["layer_3_notified_price"],
                "separate_pbs_benchmark": rep["separate_pbs_benchmark"],
                "aggregation_policy": rep["aggregation_policy"],
            }
            ctx.add_card("receipt_audit", f"HaqCheck Audit — {rec.store_label}", compact)
            return compact

        return ctx.execute_tracked(
            "verify_confirmed_receipt",
            _run,
            summary_builder=lambda r: (
                f"Audited confirmed receipt ({r.get('store_label')}): arithmetic={r.get('layer_1_arithmetic', {}).get('status')}, "
                f"diff=PKR {r.get('layer_1_arithmetic', {}).get('grand_total_difference_pkr')}."
                if r.get("audit_id")
                else str(r.get("message", "Receipt audit requires user confirmation first."))
            ),
        )

    def get_receipt_evidence_report_tool(receipt_id: str = "") -> dict[str, Any]:
        """Retrieve the existing structured HaqCheck Consumer Evidence Report for an audited receipt."""

        def _run() -> dict[str, Any]:
            rec = _resolve_receipt(receipt_id)
            if rec is None:
                return {"found": False, "message": "No receipt found in your household."}
            bundle = generate_evidence_report(ctx.db, household_id=ctx.household_id, receipt_id=rec.id)
            return bundle

        return ctx.execute_tracked(
            "get_receipt_evidence_report",
            _run,
            summary_builder=lambda r: f"Retrieved HaqCheck Consumer Evidence Report (audit_id={r.get('audit_id')}).",
        )

    def prepare_complaint_draft_tool(receipt_id: str = "", language: str = "en") -> dict[str, Any]:
        """Prepare a neutral, draft-only consumer billing clarification letter from confirmed audit evidence (NEVER submitted automatically)."""

        def _run() -> dict[str, Any]:
            rec = _resolve_receipt(receipt_id)
            if rec is None:
                return {"found": False, "message": "No receipt found in your household."}
            lang = "ur" if language.strip().lower() == "ur" else "en"
            return prepare_complaint_draft(
                ctx.db,
                household_id=ctx.household_id,
                receipt_id=rec.id,
                language=lang,
            )

        return ctx.execute_tracked(
            "prepare_complaint_draft",
            _run,
            summary_builder=lambda r: (
                f"Prepared draft-only complaint letter ({r.get('language')}, auto_submitted=False)."
                if r.get("id")
                else "Could not prepare complaint draft."
            ),
        )

    return [
        get_confirmed_receipt_summary,
        verify_confirmed_receipt_tool,
        get_receipt_evidence_report_tool,
        prepare_complaint_draft_tool,
    ]
