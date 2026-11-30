# Rashan360 AI — Adaptive Agent Events Foundation

## 1. Transactional Event Recording (`backend/app/services/events.py`)
Every meaningful backend state change writes a `household_events` row inside the **same database transaction** as the domain mutation, guarded by `UNIQUE(household_id, idempotency_key)`:
- `BUDGET_CREATED` — emitted by `POST /api/v1/budget`
- `BUDGET_ADJUSTED` — emitted by `POST /api/v1/budget/adjustments`
- `PURCHASE_CONFIRMED` — emitted by `POST /api/v1/purchases`
- `PANTRY_UPDATED` — emitted by `POST/PATCH/DELETE /api/v1/pantry`
- `REQUIREMENT_UPDATED` — emitted by `POST/PATCH/DELETE /api/v1/requirements`
- `PRICE_SNAPSHOT_IMPORTED`, `PLAN_APPROVED`, `PLAN_REVIEW_REQUESTED` — schema-ready for Phases 4, 7, and 10.

If a transaction rolls back, no orphan event is committed. Repeated requests with the same `idempotency_key` do not create duplicate events.

## 2. Phase 10 Consumption Architecture
In Phase 10, the Adaptive Replanning workflow will:
1. Query pending `household_events` for the active household (triggered on data import or explicit user refresh — never claiming unimplemented background daemons).
2. Create a `plan_revision_requests` row referencing `triggering_event_id` and `shopping_plan_id`.
3. Run deterministic optimization tools to create a new `proposed` `shopping_plan_versions` row.
4. Present the diff to the user and activate the new version only after explicit confirmation.
