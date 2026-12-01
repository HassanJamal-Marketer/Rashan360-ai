# Deterministic Arithmetic Audit (`Layer 1`)

- **Arithmetic**: Integer paisa (`1 PKR = 100 paisa`) + `Decimal` (`ROUND_HALF_UP`). Never uses LLM arithmetic.
- **Classifications**: `ARITHMETIC_MATCH`, `LINE_TOTAL_DISCREPANCY`, `SUBTOTAL_DISCREPANCY`, `DISCOUNT_DISCREPANCY`, `TAX_CALCULATION_DISCREPANCY`, `GRAND_TOTAL_DISCREPANCY`, `POTENTIAL_DUPLICATE_CHARGE`, `UNEXPLAINED_CHARGE`, `INSUFFICIENT_INFORMATION`.
- **Tax Basis Safety**:
  - `exclusive`: `expected_grand = expected_subtotal - discount + tax + additional_charges`
  - `inclusive`: `expected_grand = expected_subtotal - discount + additional_charges` (never double-counts tax)
  - `unknown` with `tax > 0`: returns `INSUFFICIENT_INFORMATION` until user clarifies tax basis.
- **Duplicate Lines**: Identical lines are flagged as `POTENTIAL_DUPLICATE_CHARGE` (`review_required=True`) — never asserted as proof of duplicate charging.
- **Non-Aggregation**: Overlapping line/subtotal/grand-total errors are linked via `overlaps_with` and never summed as independent losses.
