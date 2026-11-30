# Rashan360 AI — Household State & Plan Versioning

## 1. Anonymous Session Isolation (`backend/app/security/session.py`)
- Calling `GET /api/v1/household` issues two server-generated cookies when no active session exists:
  - `rashan360_session`: opaque random token (`HttpOnly`, `SameSite=Lax`, `Secure` in production); only its SHA-256 hash is stored in `household_sessions`.
  - `rashan360_csrf`: double-submit CSRF token readable by the SPA and required in the `X-CSRF-Token` header on all `POST`, `PUT`, `PATCH`, and `DELETE` household requests.
- Arbitrary household IDs sent by clients are never trusted for authorization; every query filters strictly by `household.id` resolved from the server-side session.

## 2. Budget Cycles & Confirmed Spending
- Creating a new budget cycle closes prior active cycles for that household to prevent overlapping active cycles.
- Manual receipts (`POST /api/v1/receipts`) are strictly separated from confirmed purchases (`POST /api/v1/purchases`).
- Repeated purchase confirmation requests with the same `idempotency_key` return the existing purchase (`duplicate_prevented: true`) without deducting twice.

## 3. Shopping Plan Versioning
- `shopping_plans` points to an `active_version_id` in `shopping_plan_versions`.
- Approved plan versions remain immutable; proposed replans create a new `version_number` with `previous_version_id` and require explicit user confirmation before becoming active (Phases 7 & 10).
