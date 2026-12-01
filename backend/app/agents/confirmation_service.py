"""Server-controlled human approval confirmation & cancellation engine.

Security guarantees:
- Validates household session ownership strictly (404 on cross-household access).
- Prevents replay & concurrent double execution via single-use atomic status transition (409).
- Rejects expired actions (409).
- Rejects stale household state when `household_state_hash` changed since proposal (409).
- Rejects modified canonical payloads if caller supplies a mismatched payload hash/override (409).
- Executes ONLY through existing authorized backend services (plan approval, confirmed purchase, budget adjustment).
"""

from __future__ import annotations

import json
import threading
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

_CONFIRM_LOCK = threading.Lock()

from app.models.adaptive import AdaptivePlanRevision
from app.models.assistant import AssistantPendingAction
from app.models.base import utcnow
from app.models.household import BudgetAdjustment, BudgetCycle
from app.models.planning import ShoppingPlan, ShoppingPlanVersion
from app.services.adaptive.notification_service import resolve_notifications_for_revision
from app.services.events import record_household_event
from app.services.haqcheck.receipt_service import record_confirmed_receipt_purchase
from app.tools.context import ToolExecutionContext
from app.utils.finance import minor_to_pkr_str


def _serialize_action(action: AssistantPendingAction) -> dict[str, Any]:
    return {
        "id": action.id,
        "conversation_id": action.conversation_id,
        "action_type": action.action_type,
        "title": action.title,
        "summary": action.summary,
        "canonical_payload": json.loads(action.canonical_payload_json or "{}"),
        "plan_version_id": action.plan_version_id,
        "status": action.status,
        "created_at": action.created_at.isoformat(),
        "expires_at": action.expires_at.isoformat(),
        "resolved_at": action.resolved_at.isoformat() if action.resolved_at else None,
        "execution_result": json.loads(action.execution_result_json or "{}"),
    }


def list_pending_actions(
    db: Session,
    *,
    household_id: str,
    conversation_id: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(AssistantPendingAction).where(
        AssistantPendingAction.household_id == household_id
    )
    if conversation_id:
        stmt = stmt.where(AssistantPendingAction.conversation_id == conversation_id)
    rows = db.scalars(stmt.order_by(AssistantPendingAction.created_at.desc()).limit(50)).all()
    return [_serialize_action(r) for r in rows]


def confirm_pending_action(
    db: Session,
    *,
    household_id: str,
    action_id: str,
    expected_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Explicitly confirm and execute a single-use pending action after full freshness & ownership checks."""
    with _CONFIRM_LOCK:
        return _confirm_pending_action_locked(
            db,
            household_id=household_id,
            action_id=action_id,
            expected_payload=expected_payload,
        )


def _confirm_pending_action_locked(
    db: Session,
    *,
    household_id: str,
    action_id: str,
    expected_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    action = db.scalar(
        select(AssistantPendingAction).where(
            AssistantPendingAction.id == action_id,
            AssistantPendingAction.household_id == household_id,
        )
    )
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pending action not found in your household session.",
        )

    if action.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Action '{action_id}' has already been resolved (status={action.status}). Replay is not allowed.",
        )

    now = utcnow()
    # Normalize naive vs aware datetimes safely for SQLite
    exp = action.expires_at
    if exp.tzinfo is None:
        now_cmp = now.replace(tzinfo=None)
    else:
        now_cmp = now
    if now_cmp > exp:
        action.status = "expired"
        action.resolved_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This pending approval action has expired. Please ask the assistant to prepare a fresh proposal.",
        )

    stored_payload = json.loads(action.canonical_payload_json or "{}")
    if expected_payload is not None:
        if json.dumps(expected_payload, sort_keys=True) != json.dumps(stored_payload, sort_keys=True):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Submitted action payload does not match the server-stored canonical action payload.",
            )

    # Check household state freshness so stale proposals cannot silently execute
    ctx = ToolExecutionContext(
        db=db,
        household_id=household_id,
        conversation_id=action.conversation_id,
    )
    current_hash = ctx.compute_household_state_hash()
    if current_hash != action.household_state_hash:
        action.status = "expired"
        action.resolved_at = now
        if action.action_type == "APPROVE_PLAN_REVISION":
            rev_id = stored_payload.get("revision_id")
            if rev_id:
                rev_obj = db.get(AdaptivePlanRevision, rev_id)
                if rev_obj is not None and rev_obj.revision_status in ("PROPOSED", "AWAITING_APPROVAL"):
                    rev_obj.revision_status = "SUPERSEDED"
                    rev_obj.resolved_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Household state changed after this proposal was prepared. Please generate a fresh proposal.",
        )

    # Atomic conditional UPDATE guarantees only a single confirmation ever succeeds
    upd = db.execute(
        update(AssistantPendingAction)
        .where(
            AssistantPendingAction.id == action_id,
            AssistantPendingAction.household_id == household_id,
            AssistantPendingAction.status == "pending",
        )
        .values(status="confirmed", resolved_at=now)
    )
    if upd.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Action '{action_id}' was already resolved concurrently.",
        )
    db.flush()

    try:
        if action.action_type == "APPROVE_SHOPPING_PLAN":
            plan_id = stored_payload["plan_id"]
            ver_id = stored_payload["plan_version_id"]
            sp = db.scalar(
                select(ShoppingPlan).where(
                    ShoppingPlan.id == plan_id,
                    ShoppingPlan.household_id == household_id,
                )
            )
            spv = db.get(ShoppingPlanVersion, ver_id)
            if sp is None or spv is None or spv.shopping_plan_id != sp.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target shopping plan version not found in your household.",
                )
            prev_approved = db.scalars(
                select(ShoppingPlan).where(
                    ShoppingPlan.household_id == household_id,
                    ShoppingPlan.plan_status == "approved",
                    ShoppingPlan.id != sp.id,
                )
            ).all()
            for old_sp in prev_approved:
                old_sp.plan_status = "superseded"
            sp.plan_status = "approved"
            sp.active_version_id = spv.id
            sp.updated_at = now
            spv.approval_status = "approved"
            spv.approved_at = now
            record_household_event(
                db,
                household_id=household_id,
                event_type="PLAN_APPROVED",
                entity_type="shopping_plan_version",
                entity_id=spv.id,
                payload={
                    "plan_id": sp.id,
                    "estimated_total_minor": spv.estimated_total_minor,
                    "protected_reserve_minor": spv.protected_reserve_minor,
                },
                idempotency_key=f"plan_approved:{household_id}:{spv.id}",
            )
            exec_result = {
                "plan_id": sp.id,
                "plan_version_id": spv.id,
                "plan_status": "approved",
                "budget_deducted": False,
            }
        elif action.action_type == "APPROVE_PLAN_REVISION":
            rev_id = stored_payload["revision_id"]
            rev = db.scalar(
                select(AdaptivePlanRevision).where(
                    AdaptivePlanRevision.id == rev_id,
                    AdaptivePlanRevision.household_id == household_id,
                )
            )
            if rev is None or rev.revision_status not in {"PROPOSED", "AWAITING_APPROVAL"}:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Target plan revision is no longer eligible for approval.",
                )
            sp = db.scalar(
                select(ShoppingPlan).where(
                    ShoppingPlan.id == rev.original_plan_id,
                    ShoppingPlan.household_id == household_id,
                )
            )
            orig_ver = db.get(ShoppingPlanVersion, rev.original_plan_version_id)
            prop_ver = (
                db.get(ShoppingPlanVersion, rev.proposed_plan_version_id)
                if rev.proposed_plan_version_id
                else None
            )
            if sp is None or prop_ver is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target shopping plan version not found.",
                )
            if orig_ver is not None and sp.active_version_id and sp.active_version_id != orig_ver.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Original approved plan version has already been superseded.",
                )
            if orig_ver is not None:
                orig_ver.approval_status = "superseded"
            prop_ver.approval_status = "approved"
            prop_ver.approved_at = now
            sp.plan_status = "approved"
            sp.active_version_id = prop_ver.id
            sp.updated_at = now
            rev.revision_status = "APPROVED"
            rev.resolved_at = now
            resolve_notifications_for_revision(db, household_id=household_id, revision_id=rev.id)
            record_household_event(
                db,
                household_id=household_id,
                event_type="PLAN_REVISION_APPROVED",
                entity_type="adaptive_plan_revision",
                entity_id=rev.id,
                payload={
                    "plan_id": sp.id,
                    "superseded_version_id": rev.original_plan_version_id,
                    "activated_version_id": prop_ver.id,
                },
                idempotency_key=f"plan_rev_approved:{rev.id}",
            )
            exec_result = {
                "revision_id": rev.id,
                "plan_id": sp.id,
                "activated_version_id": prop_ver.id,
                "superseded_version_id": rev.original_plan_version_id,
                "plan_status": "approved",
                "budget_deducted": False,
            }
        elif action.action_type == "RECORD_RECEIPT_PURCHASE":
            exec_result = record_confirmed_receipt_purchase(
                db,
                household_id=household_id,
                receipt_id=stored_payload["receipt_id"],
                idempotency_key=f"adk-action-{action.single_use_token}",
                confirmed_grocery_total_minor=int(stored_payload["confirmed_grocery_total_minor"]),
                acknowledge_potential_duplicates=False,
            )
        elif action.action_type == "RECORD_BUDGET_ADJUSTMENT":
            cycle = db.scalar(
                select(BudgetCycle)
                .where(BudgetCycle.household_id == household_id, BudgetCycle.status == "active")
                .order_by(BudgetCycle.created_at.desc())
            )
            if cycle is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No active budget cycle found.",
                )
            amt = int(stored_payload["adjustment_amount_minor"])
            reason = str(stored_payload.get("adjustment_reason", "User confirmed adjustment"))
            adj = BudgetAdjustment(
                budget_cycle_id=cycle.id,
                adjustment_amount_minor=amt,
                adjustment_reason=reason,
                confirmation_status="confirmed",
            )
            db.add(adj)
            db.flush()
            record_household_event(
                db,
                household_id=household_id,
                event_type="BUDGET_ADJUSTED",
                entity_type="budget_adjustment",
                entity_id=adj.id,
                payload={"budget_cycle_id": cycle.id, "adjustment_amount_minor": amt},
                idempotency_key=f"adk-budget-adj-{action.single_use_token}",
            )
            exec_result = {
                "adjustment_id": adj.id,
                "adjustment_amount_pkr": minor_to_pkr_str(amt),
                "reason": reason,
            }
        else:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported action type.")
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Action execution failed safely: {exc}",
        ) from exc

    action.execution_result_json = json.dumps(exec_result)
    db.commit()
    db.refresh(action)
    return _serialize_action(action)


def cancel_pending_action(
    db: Session,
    *,
    household_id: str,
    action_id: str,
) -> dict[str, Any]:
    """Cancel a pending action without executing any changes."""
    action = db.scalar(
        select(AssistantPendingAction).where(
            AssistantPendingAction.id == action_id,
            AssistantPendingAction.household_id == household_id,
        )
    )
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pending action not found in your household session.",
        )
    if action.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Action '{action_id}' is already '{action.status}'.",
        )
    action.status = "cancelled"
    action.resolved_at = utcnow()
    db.commit()
    db.refresh(action)
    return _serialize_action(action)
