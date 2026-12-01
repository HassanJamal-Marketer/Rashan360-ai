"""Server-side trusted execution context for all Rashan360 ADK tools.

Security invariants:
- household_id is resolved strictly from the authenticated server-side session cookie,
  NEVER from LLM tool arguments.
- Enforces max_tool_calls in backend Python code to prevent infinite loops or quota burn.
- Captures genuine, real-time tool execution traces (never fabricated).
- Computes deterministic household_state_hash for stale-state detection on pending actions.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.models.household import BudgetAdjustment, BudgetCycle, Household
from app.models.operations import GroceryRequirement, PantryItem
from app.models.planning import Purchase, ShoppingPlan

T = TypeVar("T")


class ToolLimitExceededError(RuntimeError):
    """Raised when an ADK run attempts to exceed ADK_MAX_TOOL_CALLS."""


@dataclass
class ToolTraceRecord:
    tool_name: str
    execution_id: str
    started_at: datetime
    completed_at: datetime
    duration_ms: int
    status: str  # completed | failed | blocked
    safe_summary: str
    source_references: list[dict[str, Any]] = field(default_factory=list)
    error_code: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "execution_id": self.execution_id,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat(),
            "duration_ms": self.duration_ms,
            "status": self.status,
            "safe_summary": self.safe_summary,
            "source_references": self.source_references,
            "error_code": self.error_code,
        }


@dataclass
class ToolExecutionContext:
    """Trusted server-side context injected into every ADK tool closure."""

    db: Session
    household_id: str
    conversation_id: str
    max_tool_calls: int = 10
    tool_call_count: int = 0
    traces: list[ToolTraceRecord] = field(default_factory=list)
    source_references: list[dict[str, Any]] = field(default_factory=list)
    structured_cards: list[dict[str, Any]] = field(default_factory=list)
    pending_actions_created: list[dict[str, Any]] = field(default_factory=list)

    def add_source_references(self, refs: list[dict[str, Any]]) -> None:
        seen = {json.dumps(r, sort_keys=True) for r in self.source_references}
        for ref in refs:
            key = json.dumps(ref, sort_keys=True)
            if key not in seen:
                self.source_references.append(ref)
                seen.add(key)

    def add_card(self, card_type: str, title: str, data: dict[str, Any]) -> None:
        self.structured_cards.append({"card_type": card_type, "title": title, "data": data})

    def compute_household_state_hash(self) -> str:
        """Deterministic fingerprint of household budget/pantry/requirements/plans for staleness checks."""
        cycle = self.db.scalar(
            select(BudgetCycle)
            .where(BudgetCycle.household_id == self.household_id, BudgetCycle.status == "active")
            .order_by(BudgetCycle.created_at.desc())
        )
        adj_sum = (
            self.db.scalar(
                select(func.coalesce(func.sum(BudgetAdjustment.adjustment_amount_minor), 0)).where(
                    BudgetAdjustment.budget_cycle_id == (cycle.id if cycle else ""),
                    BudgetAdjustment.confirmation_status == "confirmed",
                )
            )
            or 0
        )
        purch_sum = (
            self.db.scalar(
                select(func.coalesce(func.sum(Purchase.confirmed_total_minor), 0)).where(
                    Purchase.budget_cycle_id == (cycle.id if cycle else ""),
                    Purchase.confirmation_status == "confirmed",
                )
            )
            or 0
        )
        pantry_cnt = (
            self.db.scalar(
                select(func.count()).select_from(PantryItem).where(PantryItem.household_id == self.household_id)
            )
            or 0
        )
        req_cnt = (
            self.db.scalar(
                select(func.count())
                .select_from(GroceryRequirement)
                .where(GroceryRequirement.household_id == self.household_id)
            )
            or 0
        )
        plan = self.db.scalar(
            select(ShoppingPlan)
            .where(ShoppingPlan.household_id == self.household_id)
            .order_by(ShoppingPlan.updated_at.desc())
        )
        raw = json.dumps(
            {
                "household_id": self.household_id,
                "cycle_id": cycle.id if cycle else None,
                "allocated": cycle.allocated_budget_minor if cycle else 0,
                "opening": cycle.opening_spending_minor if cycle else 0,
                "adj_sum": int(adj_sum),
                "purch_sum": int(purch_sum),
                "pantry_cnt": int(pantry_cnt),
                "req_cnt": int(req_cnt),
                "active_plan_ver": plan.active_version_id if plan else None,
                "plan_status": plan.plan_status if plan else None,
            },
            sort_keys=True,
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def execute_tracked(
        self,
        tool_name: str,
        fn: Callable[[], dict[str, Any]],
        *,
        summary_builder: Callable[[dict[str, Any]], str],
        refs_builder: Callable[[dict[str, Any]], list[dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        """Run a tool function with limit enforcement and genuine execution trace recording."""
        exec_id = uuid.uuid4().hex[:16]
        started = utcnow()
        t0 = time.perf_counter()

        if self.tool_call_count >= self.max_tool_calls:
            completed = utcnow()
            self.traces.append(
                ToolTraceRecord(
                    tool_name=tool_name,
                    execution_id=exec_id,
                    started_at=started,
                    completed_at=completed,
                    duration_ms=0,
                    status="blocked",
                    safe_summary=f"Tool call limit ({self.max_tool_calls}) reached; execution stopped safely.",
                    error_code="TOOL_CALL_LIMIT_REACHED",
                )
            )
            return {
                "status": "error",
                "error_code": "TOOL_CALL_LIMIT_REACHED",
                "message": f"Maximum tool calls per request ({self.max_tool_calls}) reached.",
            }

        self.tool_call_count += 1
        try:
            result = fn()
            dt_ms = int((time.perf_counter() - t0) * 1000)
            completed = utcnow()
            refs = refs_builder(result) if refs_builder else []
            if refs:
                self.add_source_references(refs)
            self.traces.append(
                ToolTraceRecord(
                    tool_name=tool_name,
                    execution_id=exec_id,
                    started_at=started,
                    completed_at=completed,
                    duration_ms=dt_ms,
                    status="completed",
                    safe_summary=summary_builder(result),
                    source_references=refs,
                )
            )
            return result
        except Exception as exc:  # noqa: BLE001
            dt_ms = int((time.perf_counter() - t0) * 1000)
            completed = utcnow()
            self.traces.append(
                ToolTraceRecord(
                    tool_name=tool_name,
                    execution_id=exec_id,
                    started_at=started,
                    completed_at=completed,
                    duration_ms=dt_ms,
                    status="failed",
                    safe_summary=f"Tool {tool_name} failed safely ({type(exc).__name__}).",
                    error_code=type(exc).__name__,
                )
            )
            return {
                "status": "error",
                "error_code": type(exc).__name__,
                "message": str(exc)[:240],
            }

    def get_household(self) -> Household:
        hh = self.db.get(Household, self.household_id)
        if hh is None:
            raise ValueError("Authenticated household session not found.")
        return hh
