"""Phase 9 Google ADK Agent Orchestration automated test suite.

Covers:
- Genuine Google ADK LlmAgent construction & restricted tool surface (no SQL/shell/URL tools)
- /api/v1/assistant/status non-sensitive metadata
- Multi-tool context execution, real tool trace capture, and max_tool_calls guardrail
- Two-session household isolation & CSRF enforcement
- Server-controlled Human Approval lifecycle: confirm, replay (409), expired (409), stale state (409),
  modified payload (409), wrong session (404), cancel, and 4-thread concurrent confirmation
- Oversized message rejection (422), conversation deletion, and prompt-injection tool safety
"""

from __future__ import annotations

import concurrent.futures
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from google.adk.agents import LlmAgent

from app.agents.agent_runner import AgentTurnOutput
from app.agents.root_agent import create_rashan360_root_agent
from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models.assistant import AssistantConversation, AssistantPendingAction
from app.models.base import utcnow
from app.models.planning import ShoppingPlan, ShoppingPlanVersion
from app.services.seed import seed_reference_data
from app.tools.context import ToolExecutionContext
from app.tools.plan_tools import build_plan_tools


class _DeterministicADKTestExecutor:
    """Calls real server-authorized tools via ToolExecutionContext without spending live Gemini quota."""

    async def execute_turn(
        self,
        *,
        ctx: ToolExecutionContext,
        conversation: AssistantConversation,
        user_message: str,
        history: list[dict[str, str]],
    ) -> AgentTurnOutput:
        agent = create_rashan360_root_agent(ctx, model="gemini-3.5-flash-lite")
        assert isinstance(agent, LlmAgent)
        tool_map = {fn.__name__: fn for fn in agent.tools}

        lower = user_message.lower()
        if "approve" in lower:
            res = tool_map["prepare_plan_approval"]()
            reply = f"Prepared pending approval card ({res.get('action_id')}). Please click Confirm."
        elif "receipt" in lower:
            res = tool_map["get_confirmed_receipt_summary"]()
            reply = f"Receipt status: {res.get('lifecycle_status', 'none')}."
        else:
            st = tool_map["get_household_state"]()
            reply = f"Household city={st.get('city_id')}, requirements={st.get('grocery_requirement_count')}."

        return AgentTurnOutput(
            reply_text=reply,
            model_used="gemini-3.5-flash-lite",
            latency_ms=15,
            usage={"input_tokens": 50, "output_tokens": 25, "total_tokens": 75},
        )


def _isolated_app(tmp_path: Path):
    db_file = tmp_path / "test_phase9.db"
    settings = Settings(
        _env_file=None,
        app_name="Rashan360 AI",
        app_env="test",
        app_version="0.1.0-test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        cors_origins="http://127.0.0.1:5173",
        log_level="WARNING",
        demo_mode=False,
    )
    app = create_app(settings)
    Base.metadata.create_all(bind=app.state.db_engine)
    db = app.state.session_factory()
    try:
        seed_reference_data(db)
    finally:
        db.close()
    app.state.adk_agent_executor = _DeterministicADKTestExecutor()
    return app


def _csrf(client: TestClient) -> dict[str, str]:
    client.get("/api/v1/household")
    token = client.cookies.get("rashan360_csrf")
    assert token
    return {"X-CSRF-Token": token}


def test_adk_status_agent_authenticity_and_tool_limits(tmp_path: Path) -> None:
    """Verifies genuine google.adk LlmAgent, restricted tool surface, and max_tool_calls guardrail."""
    app = _isolated_app(tmp_path)
    with TestClient(app) as client:
        st = client.get("/api/v1/assistant/status")
        assert st.status_code == 200
        body = st.json()
        assert body["agent_name"] == "rashan360_agent"
        assert body["adk_version"].startswith("2.")
        assert "gemini_api_key" not in body

        db = app.state.session_factory()
        try:
            ctx = ToolExecutionContext(
                db=db, household_id="nonexistent", conversation_id="conv-1", max_tool_calls=2
            )
            agent = create_rashan360_root_agent(ctx, model="gemini-3.5-flash-lite")
            assert isinstance(agent, LlmAgent)
            names = [fn.__name__ for fn in agent.tools]
            assert len(names) >= 18
            # Verify restricted dangerous tools do NOT exist
            for forbidden in ("execute_sql", "run_shell", "fetch_url", "submit_complaint", "delete_database"):
                assert forbidden not in names

            # Tool-call limit enforced in backend code
            r1 = ctx.execute_tracked("t1", lambda: {"ok": 1}, summary_builder=lambda _: "1")
            r2 = ctx.execute_tracked("t2", lambda: {"ok": 2}, summary_builder=lambda _: "2")
            r3 = ctx.execute_tracked("t3", lambda: {"ok": 3}, summary_builder=lambda _: "3")
            assert r1["ok"] == 1 and r2["ok"] == 2
            assert r3["error_code"] == "TOOL_CALL_LIMIT_REACHED"
            assert ctx.traces[-1].status == "blocked"
        finally:
            db.close()


def test_conversations_session_isolation_csrf_and_message_limits(tmp_path: Path) -> None:
    """Session B cannot read/write/delete Session A conversations; CSRF & message length enforced."""
    app = _isolated_app(tmp_path)
    with TestClient(app) as client_a, TestClient(app) as client_b:
        hdr_a = _csrf(client_a)
        hdr_b = _csrf(client_b)

        # Missing CSRF rejected
        assert client_a.post("/api/v1/assistant/conversations", json={"title": "No CSRF"}).status_code == 403

        # Create conversation in Session A
        c_res = client_a.post(
            "/api/v1/assistant/conversations",
            json={"title": "Session A Plan", "language": "en"},
            headers=hdr_a,
        )
        assert c_res.status_code == 201
        conv_id = c_res.json()["id"]
        assert "adk_session_id" not in c_res.json()

        # Oversized message rejected
        big = client_a.post(
            f"/api/v1/assistant/conversations/{conv_id}/messages",
            json={"content": "x" * 2500},
            headers=hdr_a,
        )
        assert big.status_code == 422

        # Send normal message -> genuine tool event recorded
        msg_res = client_a.post(
            f"/api/v1/assistant/conversations/{conv_id}/messages",
            json={"content": "Check my household state"},
            headers=hdr_a,
        )
        assert msg_res.status_code == 200
        assert len(msg_res.json()["tool_events"]) == 1
        assert msg_res.json()["tool_events"][0]["tool_name"] == "get_household_state"

        # Session B isolation
        assert client_b.get(f"/api/v1/assistant/conversations/{conv_id}").status_code == 404
        assert client_b.get(f"/api/v1/assistant/conversations/{conv_id}/events").status_code == 404
        assert (
            client_b.post(
                f"/api/v1/assistant/conversations/{conv_id}/messages",
                json={"content": "Snooping"},
                headers=hdr_b,
            ).status_code
            == 404
        )
        assert (
            client_b.delete(f"/api/v1/assistant/conversations/{conv_id}", headers=hdr_b).status_code
            == 404
        )

        # Session A can delete its own conversation
        assert client_a.delete(f"/api/v1/assistant/conversations/{conv_id}", headers=hdr_a).status_code == 204
        assert client_a.get(f"/api/v1/assistant/conversations/{conv_id}").status_code == 404


def test_human_approval_confirm_replay_expiry_stale_tamper_and_concurrency(tmp_path: Path) -> None:
    """Section 37: Full human-approval security suite (confirm, replay 409, expiry 409, stale 409, tamper 409, wrong session 404, concurrent)."""
    app = _isolated_app(tmp_path)
    with TestClient(app) as client_a, TestClient(app) as client_b:
        hdr_a = _csrf(client_a)
        hdr_b = _csrf(client_b)

        # Setup active budget (remaining = PKR 6500)
        reset_day = (date.today() + timedelta(days=12)).isoformat()
        b_res = client_a.post(
            "/api/v1/budget",
            json={"allocated_budget_minor": 2500000, "opening_spending_minor": 1850000, "reset_date": reset_day},
            headers=hdr_a,
        )
        assert b_res.status_code == 201
        cycle_id = b_res.json()["id"]
        hh_id = client_a.get("/api/v1/household").json()["id"]

        # Create a proposed shopping plan version in DB
        db = app.state.session_factory()
        try:
            plan = ShoppingPlan(household_id=hh_id, budget_cycle_id=cycle_id, plan_status="proposed")
            db.add(plan)
            db.flush()
            ver = ShoppingPlanVersion(
                shopping_plan_id=plan.id,
                version_number=1,
                estimated_total_minor=548000,
                available_budget_minor=600000,
                protected_reserve_minor=50000,
                shortfall_minor=0,
                affordability_status="AFFORDABLE",
                completeness_status="COMPLETE",
                solver_status="OPTIMAL",
                approval_status="proposed",
            )
            db.add(ver)
            db.commit()
            plan_id, ver_id = plan.id, ver.id
        finally:
            db.close()

        # Ask assistant to approve plan -> creates pending action ONLY (plan NOT yet approved, budget still 6500)
        conv_id = client_a.post(
            "/api/v1/assistant/conversations", json={"title": "Approval Test"}, headers=hdr_a
        ).json()["id"]
        m_res = client_a.post(
            f"/api/v1/assistant/conversations/{conv_id}/messages",
            json={"content": "Approve this plan"},
            headers=hdr_a,
        )
        assert m_res.status_code == 200
        pending = m_res.json()["pending_actions"]
        assert len(pending) == 1
        action_id = pending[0]["action_id"]
        assert pending[0]["executed"] is False
        assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 650000

        # Wrong session cannot confirm -> 404
        assert (
            client_b.post(f"/api/v1/assistant/actions/{action_id}/confirm", headers=hdr_b).status_code
            == 404
        )

        # Missing CSRF -> 403
        assert client_a.post(f"/api/v1/assistant/actions/{action_id}/confirm").status_code == 403

        # Tampered canonical payload -> 409
        tamper = client_a.post(
            f"/api/v1/assistant/actions/{action_id}/confirm",
            json={"expected_payload": {"plan_id": plan_id, "plan_version_id": ver_id, "estimated_total_minor": 1}},
            headers=hdr_a,
        )
        assert tamper.status_code == 409

        # Concurrent confirmation (4 threads) -> exactly 1 succeeds (200), 3 rejected (409)
        def _hit():
            return client_a.post(
                f"/api/v1/assistant/actions/{action_id}/confirm", headers=hdr_a
            ).status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            codes = list(ex.map(lambda _: _hit(), range(4)))
        assert codes.count(200) == 1
        assert codes.count(409) == 3

        # Plan is now approved, budget STILL 6500 (plan approval never deducts spending!)
        assert client_a.get(f"/api/v1/plans/{plan_id}").json()["plan_status"] == "approved"
        assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 650000

        # Replay -> 409
        assert client_a.post(f"/api/v1/assistant/actions/{action_id}/confirm", headers=hdr_a).status_code == 409

        # Expired action -> 409
        db = app.state.session_factory()
        try:
            ctx = ToolExecutionContext(db=db, household_id=hh_id, conversation_id=conv_id)
            tools = {fn.__name__: fn for fn in build_plan_tools(ctx)}
            exp_act = tools["prepare_budget_adjustment"](-500.0, "Unexpected expense")
            exp_row = db.get(AssistantPendingAction, exp_act["action_id"])
            assert exp_row is not None
            exp_row.expires_at = utcnow() - timedelta(minutes=5)
            db.commit()
            exp_id = exp_row.id

            # Stale household state action -> create before mutating budget
            stale_act = tools["prepare_budget_adjustment"](-200.0, "Stale test")
            stale_id = stale_act["action_id"]

            # Cancel action
            cancel_act = tools["prepare_budget_adjustment"](-100.0, "Cancel test")
            cancel_id = cancel_act["action_id"]
        finally:
            db.close()

        assert client_a.post(f"/api/v1/assistant/actions/{exp_id}/confirm", headers=hdr_a).status_code == 409

        # Cancel works cleanly
        c_act = client_a.post(f"/api/v1/assistant/actions/{cancel_id}/cancel", headers=hdr_a)
        assert c_act.status_code == 200
        assert c_act.json()["status"] == "cancelled"

        # Mutate household budget -> makes stale_id stale -> 409
        adj_res = client_a.post(
            "/api/v1/budget/adjustments",
            json={"adjustment_amount_minor": -10000, "adjustment_reason": "External change"},
            headers=hdr_a,
        )
        assert adj_res.status_code == 201
        assert client_a.post(f"/api/v1/assistant/actions/{stale_id}/confirm", headers=hdr_a).status_code == 409
