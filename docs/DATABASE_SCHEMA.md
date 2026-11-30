# Rashan360 AI — Database Schema (Phase 3)

## Overview
- **Engine**: SQLite with `PRAGMA foreign_keys=ON` enforced on every connection ([db.py](file:///E:/Rashan360/backend/app/db.py)).
- **Migrations**: Managed via Alembic (`0001_phase1_baseline` -> `a305b0b34115_phase3_core_schema`).
- **Timestamps**: Stored in UTC (`DateTime(timezone=True)`); household calendar calculations use `Asia/Karachi`.
- **Private IDs**: UUIDv4 strings on household-scoped private entities; never used as a substitute for session authorization.

## Entity Relationship Diagram

```mermaid
erDiagram
    household_sessions ||--|| households : owns
    households ||--|| household_preferences : has
    households ||--o{ budget_cycles : tracks
    budget_cycles ||--o{ budget_adjustments : adjusts
    households ||--o{ pantry_items : stores
    households ||--o{ grocery_requirements : plans
    households ||--o{ quotations : records
    quotations ||--o{ quotation_items : contains
    households ||--o{ receipts : audits
    receipts ||--o{ receipt_items : lists
    receipts ||--o{ receipt_audits : runs
    receipt_audits ||--o{ audit_findings : produces
    households ||--o{ shopping_plans : creates
    shopping_plans ||--o{ shopping_plan_versions : versions
    shopping_plan_versions ||--o{ shopping_plan_items : allocates
    households ||--o{ purchases : confirms
    purchases ||--o{ purchase_items : details
    households ||--o{ household_events : emits
    households ||--o{ consent_records : logs
    cities ||--o{ stores : locates
    retailers ||--o{ stores : operates
    product_categories ||--o{ canonical_products : groups
    canonical_products ||--o{ product_variants : specializes
    brands ||--o{ product_variants : brands
    canonical_products ||--o{ product_aliases : aliases
    data_sources ||--o{ source_documents : publishes
    data_sources ||--o{ price_observations : provides
    canonical_products ||--o{ price_observations : priced_by
    canonical_products ||--o{ notified_price_rules : regulated_by
```

## Table Groups (37 Tables)
1. **Household & Session**: `household_sessions`, `households`, `household_preferences`, `budget_cycles`, `budget_adjustments`, `consent_records`
2. **Location & Catalog**: `cities`, `retailers`, `stores`, `private_shop_labels`, `product_categories`, `canonical_products`, `brands`, `product_variants`, `product_aliases`
3. **Price Provenance & Notifications**: `data_sources`, `source_documents`, `ingestion_runs`, `price_observations`, `notified_price_rules`
4. **Household Operations**: `pantry_items`, `grocery_requirements`, `substitution_preferences`, `quotations`, `quotation_items`, `receipts`, `receipt_items`, `receipt_evidence`, `receipt_audits`, `audit_findings`
5. **Plan Versioning, Purchases & Events**: `shopping_plans`, `shopping_plan_versions`, `shopping_plan_items`, `purchases`, `purchase_items`, `household_events`, `plan_revision_requests`

## Key Constraints & Indexes
- Non-negative monetary `CHECK` constraints (`amount_minor >= 0`, `allocated_budget_minor >= 0`, `confirmed_total_minor >= 0`).
- Positive quantity `CHECK` constraints (`package_quantity > 0`, `required_quantity > 0`, `quantity > 0`).
- Idempotency & dedup unique constraints: `uq_purchases_household_idemp`, `uq_events_household_idemp`, `uq_price_obs_dedup_key`, `uq_plan_version_num`.
- Composite lookup index `ix_price_obs_prod_city_date` on `(canonical_product_id, city_id, observation_date)`.
