# HaqCheck 2.0 Engine (`Phase 8`)

## Lifecycle States
`DRAFT` → `EXTRACTED` / `REVIEW_REQUIRED` → `CONFIRMED` → `AUDITED` → `ARCHIVED`

- **Extraction is NOT confirmation.**
- **Confirmation is NOT purchase recording** (emits `RECEIPT_CONFIRMED`, zero budget deduction).
- **Auditing is NOT purchase recording** (emits `RECEIPT_AUDITED`, zero budget deduction).

## Three Independent Audit Layers + Separate PBS Benchmark
1. **Layer 1 (`arithmetic_audit.py`)**: Deterministic integer-paisa + `Decimal` (`ROUND_HALF_UP`) verification of line totals, subtotal, discounts, taxes (`exclusive` / `inclusive` / `unknown`), additional charges, grand total, and potential duplicate lines.
2. **Layer 2 (`shelf_price_audit.py`)**: User-confirmed shelf-label comparison enforcing store, branch, brand, package size, observation date, promotion validity window, and membership compatibility.
3. **Layer 3 (`notified_price_audit.py`)**: Reuses `NotifiedPriceApplicabilityService` and `UnitConverter` to check active `verified_official` district notified maximums. Never invents legal caps and never bypasses blocked Punjab DOI sources.
4. **Separate PBS Statistical Benchmark (`pbs_benchmark_service.py`)**: Compares normalized unit price against authentic PBS Weekly SPI observations strictly on or before `receipt_date` (`observation_date <= receipt_date`). Always labeled `"Statistical market benchmark"` and explicitly separated from legal verification.
