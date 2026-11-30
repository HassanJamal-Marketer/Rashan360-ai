# Rashan360 AI — Data Privacy & Retention Policy (Phase 3)

## 1. Zero-PII Household Design
- Households do not require real names, CNIC, phone numbers, exact residential addresses, payment card details, or user accounts.
- Private shop references (`private_shop_labels`) and local quotations (`quotations`) remain private to the household session by default (`sharing_consent_status = 'private'`) and are never published to a shared retailer directory.

## 2. Raw Receipt & Screenshot Protection
- Raw receipt images and WhatsApp screenshots are **not** stored in SQLite, `localStorage`, or Git.
- `receipt_evidence` records only safe metadata (`retention_status = 'metadata_only'`).

## 3. Consent & Household Data Deletion
- Optional consents (`data_sharing`, `receipt_processing`, `analytics`) are tracked in `consent_records` and are never required for core manual budgeting.
- `DELETE /api/v1/household/data` deletes all private household records (`household_events`, `purchases`, `shopping_plans`, `receipts`, `quotations`, `grocery_requirements`, `pantry_items`, `consent_records`, `budget_cycles`, `private_shop_labels`, and any household-scoped `price_observations`) while preserving all public official price observations (`optional_household_id IS NULL`).
