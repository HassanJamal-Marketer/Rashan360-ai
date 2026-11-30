# Rashan360 AI — Financial Calculations Specification

## 1. Representation & Rounding (`backend/app/utils/finance.py`)
- All stored PKR amounts use integer minor units (`paisa`, 1 PKR = 100 paisa; e.g., PKR 185.50 = `18550`).
- Quantities, normalized unit prices, and ratios use Python `Decimal` with `ROUND_HALF_UP`.
- Binary floating-point arithmetic is never used for monetary totals.
- Inputs with `NaN`, `Infinity`, negative product prices, zero package quantities, or >2 decimal places in PKR are rejected with `FinancialValidationError` (`HTTP 422`).

## 2. Derived Household Budget Formula
```text
remaining_budget_minor =
    allocated_budget_minor
  + SUM(confirmed budget_adjustments.adjustment_amount_minor)
  - opening_spending_minor
  - SUM(confirmed purchases.confirmed_total_minor)
```
- Negative `remaining_budget_minor` is allowed and flagged as `is_overspent = true` (budget shortfall).
- Planned shopping baskets and unconfirmed receipts are **never** deducted from `remaining_budget_minor`.
- Daily allowance uses `Asia/Karachi` calendar days remaining until `reset_date`: returns `None` when `days_remaining <= 0`, `0` when overspent, and `ROUND_HALF_UP(remaining_minor / days_remaining)` otherwise.

## 3. Normalized Unit Price Formula
`normalized_unit_price = (amount_minor / 100) / normalized_quantity` quantized to 4 decimal places (`ROUND_HALF_UP`):
- PKR 180 / 1 kg = `180.0000` PKR/kg
- PKR 100 / 500 g (0.5 kg) = `200.0000` PKR/kg
- PKR 300 / 12 eggs = `25.0000` PKR/unit
- PKR 2500 / 5 L = `500.0000` PKR/L
