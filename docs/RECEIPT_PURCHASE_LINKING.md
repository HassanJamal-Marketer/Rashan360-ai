# Receipt-to-Purchase Linking & Duplicate Protection (`Phase 8`)

## Strict Budget Accounting Separation
- Receipt extraction (`DRAFT` / `REVIEW_REQUIRED`): **zero** budget impact.
- Receipt confirmation (`CONFIRMED` → `RECEIPT_CONFIRMED`): **zero** budget impact.
- Receipt auditing (`AUDITED` → `RECEIPT_AUDITED`): **zero** budget impact.
- Explicit user confirmation (`POST /api/v1/haqcheck/receipts/{id}/record-purchase`): creates `Purchase` + `PurchaseItem` rows, emits `PURCHASE_CONFIRMED` and `RECEIPT_LINKED_TO_PURCHASE`, and deducts the confirmed actual grocery spending (supporting exclusion of non-grocery items).

## Duplicate Prevention & Idempotency
- Multi-signal duplicate detection checks purchase date window (`±2 days`), total amount, receipt reference, and overlapping canonical products — a matching total alone is never treated as proof of duplication.
- Linking a receipt to an existing purchase (`POST /api/v1/haqcheck/receipts/{id}/link-purchase`) records `RECEIPT_LINKED_TO_PURCHASE` with **zero** additional budget deduction.
- Reusing an `idempotency_key` with conflicting material fields (`confirmed_total_minor`, `purchase_date`, `optional_receipt_id`, or canonical `items`) returns **`HTTP 409 Conflict`**.
- If a confirmed receipt purchase makes an approved shopping plan unaffordable, a `PLAN_REVIEW_REQUESTED` event is emitted without autonomously replacing the plan.
