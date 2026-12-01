# Shelf-to-Checkout Price Verification (`Layer 2`)

- **Inputs**: Confirmed receipt item + user-confirmed shelf label (`ShelfPriceEvidence`).
- **Required Compatibility Checks**:
  1. Explicit user confirmation that the shelf tag corresponds to the receipt item.
  2. Matching store and branch (when branch is specified — a shelf label from one branch does not apply to another).
  3. Matching brand and package size/unit.
  4. Observation date proximity (`|receipt_date - observation_date| <= 1 day`).
  5. Active promotional validity window (`offer_valid_from <= receipt_date <= offer_valid_until`).
  6. Resolved membership requirement and offer conditions.
- **Outcomes**: `SHELF_PRICE_MATCH`, `POTENTIAL_SHELF_PRICE_DISCREPANCY`, `CHECKOUT_LOWER_THAN_SHELF`, `INSUFFICIENT_EVIDENCE`.
- **Formula (when compatible)**: `(checkout_unit_price_minor - applicable_shelf_price_minor) * eligible_quantity` rounded `ROUND_HALF_UP`. Never claims fraud.
