# Rashan360 AI — Pantry Allocation & Shopping Plan Lifecycle

## Pantry Allocation Rules
- Expired items (`expiry_date < karachi_today()`) and unconfirmed-usability items are excluded with warnings.
- Reserved stock is subtracted before pooling compatible `(product_id, normalized_unit)` quantities.
- Stock is allocated strictly in priority order (`ESSENTIAL -> IMPORTANT -> OPTIONAL`, then `priority_order`), preventing duplicate allocation of the same inventory across requirements.

## Plan Lifecycle & Accounting Separation
- States: `draft -> proposed -> approved -> superseded / completed / cancelled`.
- **Approval (`POST /api/v1/planner/{plan_id}/confirm`)** is idempotent, transactional, bound to `expected_version_id`, and **never deducts actual household budget**.
- **Confirmed Purchase (`POST /api/v1/purchases`)** deducts only actual confirmed spending (e.g., PKR `5,500` actual vs PKR `5,480` estimated), enforces idempotency keys, and leaves the approved plan version's estimated total immutable.
