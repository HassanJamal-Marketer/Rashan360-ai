# Rashan360 AI — Phase 10 Adaptive Agent Architecture

## Overview
Phase 10 introduces **Event-Driven Adaptive Household Replanning** on top of Rashan360 AI's deterministic financial/optimization engines (`MartCompare`, `Rashan Rescue`, `HaqCheck`) and Google ADK orchestration (`google-adk==2.15.1`).

## Processing Model (Honest Architecture Disclosure)
- **Mode**: `durable_sqlite_outbox_post_commit`
- **Scheduled Background Monitoring**: `False` (no fabricated 24/7 external daemon; events are persisted atomically in SQLite's `household_events` outbox table inside the mutating transaction and processed post-commit or on-demand via `/api/v1/adaptive/evaluate`, with abandoned-claim recovery on backend startup).

## Core Modules
1. **ORM & Migration (`b1001_phase10_adaptive`)**:
   - `backend/app/models/adaptive.py`: `AdaptivePlanRevision`, `HouseholdNotification`.
   - `backend/app/models/planning.py`: Extended `HouseholdEvent` with `retry_count`, `max_retries`, `claimed_at`, `claimed_by`, `correlation_id`, `event_source`, `state_version`, `processing_note`, and durable statuses (`pending`, `processing`, `processed`, `failed_retryable`, `failed_terminal`, `ignored`, `failed`).
   - `backend/app/models/assistant.py`: Added `APPROVE_PLAN_REVISION` to `AssistantPendingAction`.
2. **Event Classifier (`backend/app/services/adaptive/event_classifier.py`)**:
   - Deterministic relevance filter preventing infinite loops (ignores lifecycle echo events like `PLAN_REVISION_PROPOSED`), ignores wrong-city and unrelated-product retail snapshots, and routes PBS updates strictly as informational market notices (`PBS_MARKET_BENCHMARK_UPDATED`) without ever overwriting retailer offers.
3. **Durable Outbox Event Processor (`backend/app/services/adaptive/event_processor.py`)**:
   - Atomic claims via module-level `_CLAIM_LOCK` + conditional `UPDATE ... WHERE event_status IN ('pending', 'failed_retryable')`.
   - Bounded retry transitions (`failed_retryable` -> `failed_terminal` at `max_retries`).
   - Startup recovery (`recover_stale_claims`) wired into `backend/app/main.py` lifespan.
4. **Deterministic Evaluator & Replanning (`backend/app/services/adaptive/replanning_service.py`)**:
   - Reuses `calculate_budget_snapshot` and `optimize_grocery_basket` without duplicating optimization logic.
   - Single consistent partial-purchase remaining-requirement accounting (subtracts confirmed cycle `PurchaseItem` quantities from `GroceryRequirement` so purchased items are never double-deducted or re-planned).
   - Generates grounded `deterministic_template` explanations so the entire adaptive pipeline works 100% deterministically without Gemini.
5. **Plan Diff & Financial Comparison (`backend/app/services/adaptive/plan_diff_service.py`)**:
   - Per-product change classification (`UNCHANGED`, `PRICE_CHANGED`, `QUANTITY_CHANGED`, `STORE_CHANGED`, `SUBSTITUTION_PROPOSED`, `DEFERRED`, `NO_LONGER_REQUIRED`, `UNAVAILABLE`, `NEW_REQUIREMENT`).
   - Exact integer-paisa financial comparison preserving `protected_reserve_minor`, never counting estimated savings as household income, and never deducting budget on plan approval.
6. **Human-Approval Lifecycle (`backend/app/services/adaptive/revision_lifecycle.py` & `backend/app/agents/confirmation_service.py`)**:
   - Preparing approval creates a server-controlled, single-use `AssistantPendingAction` (`APPROVE_PLAN_REVISION`) bound to `household_state_hash`.
   - Confirming atomically activates `proposed_plan_version_id`, supersedes the previous version, resolves notifications, and rejects stale/replayed/concurrent requests with `HTTP 409`.
7. **ADK Adaptive Tools (`backend/app/tools/adaptive_tools.py`)**:
   - 4 compact tools (`get_pending_plan_reviews`, `get_plan_impact_analysis`, `evaluate_active_plan`, `prepare_revision_approval`) registered in `tool_registry.py` (26 tools total across 7 groups).
8. **Frontend UI (`frontend/src/features/adaptive/AdaptiveReviewPanel.tsx`)**:
   - Compact review banner mounted on `HomePage.tsx`; full impact analysis, plan diff, explicit Approve/Reject controls, and notification dismissal mounted on `RescuePage.tsx`.
