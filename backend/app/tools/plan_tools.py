"""Group 6: Plan Management & Server-Controlled Pending Approval ADK tools.

CRITICAL SECURITY INVARIANT:
- Tools NEVER approve shopping plans, record purchases, or mutate budgets directly.
- They ONLY create signed, single-use, expiring `AssistantPendingAction` records bound
  to household_id, conversation_id, canonical_payload_json, and household_state_hash.
- Actual execution happens ONLY when the user explicitly clicks Confirm in the UI/API.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any, Callable

from sqlalchemy import select

from app.models.assistant import AssistantPendingAction
from app.models.base import utcnow
from app.models.operations import Receipt
from app.models.planning import ShoppingPlan, ShoppingPlanVersion
from app.tools.context import ToolExecutionContext
from app.utils.finance import minor_to_pkr_str


def build_plan_tools(ctx: ToolExecutionContext) -> list[Callable[..., dict[str, Any]]]:
    """Create plan read tools and pending-approval preparation tools."""

    def _create_pending_action(
        *,
        action_type: str,
        title: str,
        summary: str,
        canonical_payload: dict[str, Any],
        plan_version_id: str | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        action = AssistantPendingAction(
            household_id=ctx.household_id,
            conversation_id=ctx.conversation_id,
            action_type=action_type,
            title=title,
            summary=summary,
            canonical_payload_json=json.dumps(canonical_payload, sort_keys=True),
            plan_version_id=plan_version_id,
            household_state_hash=ctx.compute_household_state_hash(),
            status="pending",
            created_at=now,
            expires_at=now + timedelta(minutes=15),
        )
        ctx.db.add(action)
        ctx.db.commit()
        ctx.db.refresh(action)

        payload_out = {
            "action_id": action.id,
            "action_type": action.action_type,
            "title": action.title,
            "summary": action.summary,
            "canonical_payload": canonical_payload,
            "plan_version_id": action.plan_version_id,
            "status": action.status,
            "expires_at": action.expires_at.isoformat(),
            "executed": False,
            "requires_explicit_user_confirmation": True,
        }
        ctx.pending_actions_created.append(payload_out)
        ctx.add_card("pending_action", title, payload_out)
        return payload_out

    def get_active_shopping_plan() -> dict[str, Any]:
        """Retrieve the household's latest approved or proposed shopping plan summary."""

        def _run() -> dict[str, Any]:
            plan = ctx.db.scalar(
                select(ShoppingPlan)
                .where(ShoppingPlan.household_id == ctx.household_id)
                .order_by(ShoppingPlan.updated_at.desc())
                .limit(1)
            )
            if plan is None:
                return {"has_plan": False, "message": "No shopping plan exists yet for your household."}
            ver = ctx.db.scalar(
                select(ShoppingPlanVersion)
                .where(ShoppingPlanVersion.shopping_plan_id == plan.id)
                .order_by(ShoppingPlanVersion.version_number.desc())
                .limit(1)
            )
            return {
                "has_plan": True,
                "plan_id": plan.id,
                "plan_status": plan.plan_status,
                "active_version_id": plan.active_version_id,
                "latest_version": (
                    {
                        "plan_version_id": ver.id,
                        "version_number": ver.version_number,
                        "approval_status": ver.approval_status,
                        "affordability_status": ver.affordability_status,
                        "estimated_total_pkr": minor_to_pkr_str(ver.estimated_total_minor),
                        "protected_reserve_pkr": minor_to_pkr_str(ver.protected_reserve_minor),
                        "shortfall_pkr": minor_to_pkr_str(ver.shortfall_minor),
                    }
                    if ver
                    else None
                ),
            }

        return ctx.execute_tracked(
            "get_active_shopping_plan",
            _run,
            summary_builder=lambda r: (
                f"Retrieved shopping plan (status={r.get('plan_status')})."
                if r.get("has_plan")
                else "No existing shopping plan found."
            ),
        )

    def prepare_plan_approval(plan_version_id: str = "") -> dict[str, Any]:
        """Prepare a pending approval card for the latest proposed shopping plan. Does NOT approve the plan or deduct budget until the user explicitly clicks Confirm."""

        def _run() -> dict[str, Any]:
            ver: ShoppingPlanVersion | None = None
            if plan_version_id and plan_version_id.strip():
                candidate = ctx.db.get(ShoppingPlanVersion, plan_version_id.strip())
                if candidate is not None:
                    parent = ctx.db.get(ShoppingPlan, candidate.shopping_plan_id)
                    if parent and parent.household_id == ctx.household_id:
                        ver = candidate
            if ver is None:
                plan = ctx.db.scalar(
                    select(ShoppingPlan)
                    .where(ShoppingPlan.household_id == ctx.household_id)
                    .order_by(ShoppingPlan.updated_at.desc())
                    .limit(1)
                )
                if plan is not None:
                    ver = ctx.db.scalar(
                        select(ShoppingPlanVersion)
                        .where(ShoppingPlanVersion.shopping_plan_id == plan.id)
                        .order_by(ShoppingPlanVersion.version_number.desc())
                        .limit(1)
                    )
            if ver is None:
                return {
                    "created": False,
                    "message": "No proposed shopping plan version exists yet. Run optimize_grocery_basket first.",
                }
            return _create_pending_action(
                action_type="APPROVE_SHOPPING_PLAN",
                title=f"Approve Shopping Plan v{ver.version_number}",
                summary=(
                    f"Approve shopping plan v{ver.version_number} (estimated total PKR "
                    f"{minor_to_pkr_str(ver.estimated_total_minor)}, reserve PKR "
                    f"{minor_to_pkr_str(ver.protected_reserve_minor)}). "
                    "Approving a plan does NOT deduct your remaining budget."
                ),
                canonical_payload={
                    "plan_id": ver.shopping_plan_id,
                    "plan_version_id": ver.id,
                    "version_number": ver.version_number,
                    "estimated_total_minor": ver.estimated_total_minor,
                },
                plan_version_id=ver.id,
            )

        return ctx.execute_tracked(
            "prepare_plan_approval",
            _run,
            summary_builder=lambda r: (
                f"Prepared pending approval request for plan version {r.get('plan_version_id')} (awaiting user click)."
                if r.get("action_id")
                else "No proposed plan available to approve."
            ),
        )

    def prepare_purchase_confirmation(receipt_id: str = "") -> dict[str, Any]:
        """Prepare a pending confirmation card to record a confirmed receipt as actual grocery spending. Does NOT deduct budget until the user explicitly clicks Confirm."""

        def _run() -> dict[str, Any]:
            rec: Receipt | None = None
            if receipt_id and receipt_id.strip():
                rec = ctx.db.scalar(
                    select(Receipt).where(
                        Receipt.id == receipt_id.strip(),
                        Receipt.household_id == ctx.household_id,
                    )
                )
            else:
                rec = ctx.db.scalar(
                    select(Receipt)
                    .where(
                        Receipt.household_id == ctx.household_id,
                        Receipt.lifecycle_status.in_(("CONFIRMED", "AUDITED")),
                    )
                    .order_by(Receipt.created_at.desc())
                    .limit(1)
                )
            if rec is None:
                return {
                    "created": False,
                    "message": "No confirmed receipt found to record as a purchase.",
                }
            return _create_pending_action(
                action_type="RECORD_RECEIPT_PURCHASE",
                title=f"Record Grocery Purchase — {rec.store_label}",
                summary=(
                    f"Record actual grocery spending of PKR {minor_to_pkr_str(rec.grand_total_minor)} "
                    f"from {rec.store_label} ({rec.receipt_date.isoformat()}). "
                    "This will deduct from your active salary-cycle budget only after you click Confirm."
                ),
                canonical_payload={
                    "receipt_id": rec.id,
                    "confirmed_grocery_total_minor": rec.grand_total_minor,
                    "receipt_date": rec.receipt_date.isoformat(),
                },
            )

        return ctx.execute_tracked(
            "prepare_purchase_confirmation",
            _run,
            summary_builder=lambda r: (
                f"Prepared pending purchase confirmation card ({r.get('action_id')}, awaiting user click)."
                if r.get("action_id")
                else "No confirmed receipt available for purchase confirmation."
            ),
        )

    def prepare_budget_adjustment(amount_pkr: float, reason: str) -> dict[str, Any]:
        """Prepare a pending confirmation card for a household budget addition (+) or reduction (-). Never modifies budget until user confirms."""

        def _run() -> dict[str, Any]:
            minor = int(round(amount_pkr * 100))
            if minor == 0:
                return {"created": False, "message": "Adjustment amount cannot be zero."}
            direction = "Add" if minor > 0 else "Deduct"
            return _create_pending_action(
                action_type="RECORD_BUDGET_ADJUSTMENT",
                title=f"{direction} PKR {minor_to_pkr_str(abs(minor))} Budget Adjustment",
                summary=(
                    f"{direction} PKR {minor_to_pkr_str(abs(minor))} ({reason.strip() or 'user requested'}). "
                    "Your budget will only change after you click Confirm."
                ),
                canonical_payload={
                    "adjustment_amount_minor": minor,
                    "adjustment_reason": reason.strip()[:200] or "Assistant proposed adjustment",
                },
            )

        return ctx.execute_tracked(
            "prepare_budget_adjustment",
            _run,
            summary_builder=lambda r: (
                f"Prepared pending budget adjustment confirmation ({r.get('action_id')})."
                if r.get("action_id")
                else "Budget adjustment not created."
            ),
        )

    return [
        get_active_shopping_plan,
        prepare_plan_approval,
        prepare_purchase_confirmation,
        prepare_budget_adjustment,
    ]
