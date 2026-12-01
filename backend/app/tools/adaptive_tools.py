"""Group 7: Event-Driven Adaptive Replanning ADK tools (compact, token-optimized).

All tools resolve household identity strictly from server-side ToolExecutionContext
and NEVER activate a revised plan directly.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from sqlalchemy import select

from app.models.adaptive import AdaptivePlanRevision
from app.services.adaptive.notification_service import list_notifications
from app.services.adaptive.replanning_service import evaluate_and_replan_household
from app.services.adaptive.revision_lifecycle import prepare_revision_approval_action
from app.tools.context import ToolExecutionContext


def build_adaptive_tools(ctx: ToolExecutionContext) -> list[Callable[..., dict[str, Any]]]:
    """Create compact, session-bound adaptive replanning ADK tools."""

    def get_pending_plan_reviews() -> dict[str, Any]:
        """List open adaptive plan revision proposals and unread notifications for the household."""

        def _run() -> dict[str, Any]:
            revs = ctx.db.scalars(
                select(AdaptivePlanRevision)
                .where(
                    AdaptivePlanRevision.household_id == ctx.household_id,
                    AdaptivePlanRevision.revision_status.in_(("PROPOSED", "AWAITING_APPROVAL")),
                )
                .order_by(AdaptivePlanRevision.created_at.desc())
                .limit(5)
            ).all()
            notifs = list_notifications(ctx.db, household_id=ctx.household_id, limit=5)
            compact_revs = []
            for r in revs:
                fin = json.loads(r.financial_comparison_json or "{}")
                compact_revs.append(
                    {
                        "revision_id": r.id,
                        "evaluation_status": r.plan_evaluation_status,
                        "revision_status": r.revision_status,
                        "remaining_budget_pkr": fin.get("actual_remaining_budget_pkr"),
                        "revised_cost_pkr": fin.get("revised_remaining_cost_pkr"),
                        "remaining_shortfall_pkr": fin.get("remaining_shortfall_pkr"),
                        "estimated_savings_pkr": fin.get("estimated_savings_pkr"),
                        "explanation": r.explanation_text,
                    }
                )
            return {
                "pending_revision_count": len(compact_revs),
                "revisions": compact_revs,
                "unread_notifications": [
                    {"title": n["title"], "severity": n["severity"], "message": n["message"][:200]}
                    for n in notifs
                    if n["status"] == "unread"
                ],
            }

        return ctx.execute_tracked(
            "get_pending_plan_reviews",
            _run,
            summary_builder=lambda r: (
                f"Found {r.get('pending_revision_count', 0)} pending plan review(s) and "
                f"{len(r.get('unread_notifications', []))} unread notification(s)."
            ),
        )

    def get_plan_impact_analysis(revision_id: str = "") -> dict[str, Any]:
        """Return compact triggering events, financial impact, and requirement-level diff for the latest (or specified) adaptive plan revision."""

        def _run() -> dict[str, Any]:
            rev: AdaptivePlanRevision | None = None
            if revision_id and revision_id.strip():
                rev = ctx.db.scalar(
                    select(AdaptivePlanRevision).where(
                        AdaptivePlanRevision.id == revision_id.strip(),
                        AdaptivePlanRevision.household_id == ctx.household_id,
                    )
                )
            else:
                rev = ctx.db.scalar(
                    select(AdaptivePlanRevision)
                    .where(AdaptivePlanRevision.household_id == ctx.household_id)
                    .order_by(AdaptivePlanRevision.created_at.desc())
                    .limit(1)
                )
            if rev is None:
                return {"found": False, "message": "No adaptive plan revision exists yet."}
            out = {
                "found": True,
                "revision_id": rev.id,
                "evaluation_status": rev.plan_evaluation_status,
                "revision_status": rev.revision_status,
                "impact_analysis": json.loads(rev.impact_analysis_json or "{}"),
                "financial_comparison": json.loads(rev.financial_comparison_json or "{}"),
                "plan_diff": json.loads(rev.plan_diff_json or "[]")[:12],
                "explanation": rev.explanation_text,
            }
            ctx.add_card("plan_impact", f"Plan Impact ({rev.plan_evaluation_status})", out)
            return out

        return ctx.execute_tracked(
            "get_plan_impact_analysis",
            _run,
            summary_builder=lambda r: (
                f"Retrieved plan impact analysis (status={r.get('evaluation_status')})."
                if r.get("found")
                else "No adaptive plan impact analysis found."
            ),
        )

    def evaluate_active_plan() -> dict[str, Any]:
        """Deterministically evaluate the active approved shopping plan against current budget, purchases, pantry, and eligible offers."""

        def _run() -> dict[str, Any]:
            res = evaluate_and_replan_household(ctx.db, household_id=ctx.household_id)
            rev = res.get("revision")
            if isinstance(rev, dict):
                return {
                    "evaluation_status": res.get("plan_evaluation_status"),
                    "revision_id": rev.get("id"),
                    "financial_comparison": rev.get("financial_comparison"),
                    "explanation": rev.get("explanation_text"),
                }
            return {
                "evaluation_status": res.get("plan_evaluation_status"),
                "explanation": res.get("explanation_text", "Active plan evaluated."),
            }

        return ctx.execute_tracked(
            "evaluate_active_plan",
            _run,
            summary_builder=lambda r: f"Evaluated active approved plan: {r.get('evaluation_status')}.",
        )

    def prepare_revision_approval(revision_id: str = "") -> dict[str, Any]:
        """Prepare a server-controlled pending approval card for an open adaptive plan revision (never activates until user clicks Confirm)."""

        def _run() -> dict[str, Any]:
            target_id = revision_id.strip()
            if not target_id:
                rev = ctx.db.scalar(
                    select(AdaptivePlanRevision)
                    .where(
                        AdaptivePlanRevision.household_id == ctx.household_id,
                        AdaptivePlanRevision.revision_status.in_(("PROPOSED", "AWAITING_APPROVAL")),
                    )
                    .order_by(AdaptivePlanRevision.created_at.desc())
                    .limit(1)
                )
                if rev is None:
                    return {"created": False, "message": "No open plan revision available to approve."}
                target_id = rev.id
            act = prepare_revision_approval_action(
                ctx.db,
                household_id=ctx.household_id,
                revision_id=target_id,
                conversation_id=ctx.conversation_id,
            )
            ctx.pending_actions_created.append(act)
            ctx.add_card("pending_action", act["title"], act)
            return act

        return ctx.execute_tracked(
            "prepare_revision_approval",
            _run,
            summary_builder=lambda r: (
                f"Prepared pending approval card for revision {r.get('revision_id')} (awaiting user click)."
                if r.get("action_id")
                else "No open plan revision to prepare."
            ),
        )

    return [
        get_pending_plan_reviews,
        get_plan_impact_analysis,
        evaluate_active_plan,
        prepare_revision_approval,
    ]
