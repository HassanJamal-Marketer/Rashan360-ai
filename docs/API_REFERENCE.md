# Rashan360 AI — API Reference (Phase 3)

All endpoints are prefixed with `/api/v1`. State-changing household endpoints require an active `rashan360_session` `HttpOnly` cookie and a matching `X-CSRF-Token` header (`rashan360_csrf` double-submit cookie).

## Public Read-Only Endpoints
- `GET /api/v1/health` — Live backend & SQLite connectivity check.
- `GET /api/v1/version` — Application name, version, and environment.
- `GET /api/v1/cities` — Provisional city list (paginated).
- `GET /api/v1/categories` — Active product categories.
- `GET /api/v1/products` — Searchable, paginated canonical products with multilingual aliases.
- `GET /api/v1/products/{id}` — Single canonical product detail.
- `GET /api/v1/data-sources` — Registered official & user data source metadata.
- `GET /api/v1/data-status` — Live record counts and official/retailer feed status.
- `GET /api/v1/prices` — Public price observations (`is_demo=false` by default; excludes private household observations).

## Validated Utility Endpoints
- `POST /api/v1/products/normalize` — Multilingual text & quantity normalization.
- `POST /api/v1/products/match` — Deterministic + RapidFuzz product matching.
- `POST /api/v1/units/convert` — Deterministic unit and multipack conversion.

## Session-Scoped Household Endpoints
- `GET /api/v1/household` / `PUT /api/v1/household` — Resolve or update household profile & preferences (issues session + CSRF cookies on first GET).
- `GET /api/v1/budget` / `POST /api/v1/budget` / `POST /api/v1/budget/adjustments` — Active budget cycle & adjustments.
- `GET|POST /api/v1/pantry`, `PATCH|DELETE /api/v1/pantry/{id}` — Pantry inventory CRUD.
- `GET|POST /api/v1/requirements`, `PATCH|DELETE /api/v1/requirements/{id}` — Grocery requirements CRUD.
- `GET|POST /api/v1/quotations`, `GET /api/v1/quotations/{id}` — Private local kiryana quotations with normalized unit prices.
- `GET|POST /api/v1/receipts`, `GET /api/v1/receipts/{id}` — Manual receipts + Layer 1 billing accuracy findings (does not auto-create purchases).
- `GET /api/v1/plans`, `GET /api/v1/plans/{id}` — Versioned shopping plans.
- `GET|POST /api/v1/purchases` — Confirmed purchases with mandatory `idempotency_key` deduplication.
- `GET /api/v1/events` — Transactional household event log.
- `DELETE /api/v1/household/data` — Deletes all private household records while preserving public official price observations.
