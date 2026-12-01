# Rashan360 AI — Phase 11 PricePulse Analytics & Personal Inflation Methodology

## 1. Data Classification & Separation
Phase 11 strictly separates all 9 data categories and never combines them into a single misleading price series:
1. PBS statistical survey observations (`PBS_MINIMUM`, `PBS_AVERAGE`, `PBS_MAXIMUM`) — statistical surveys, not executable store prices or legal maximums.
2. Official notified maximum prices (`NOTIFIED_MAXIMUM`).
3. Retailer advertised offers (`RETAILER_ADVERTISED`).
4. Private user-confirmed quotations (`USER_REPORTED_QUOTATION`).
5. Confirmed receipt observations (`USER_CONFIRMED_RECEIPT`).
6. Confirmed purchase transactions (`Purchase.confirmation_status == 'confirmed'`).
7. Approved shopping plan estimates (never counted as actual spending).
8. Proposed shopping plan estimates (never counted as actual spending).
9. Synthetic demonstration data (`is_demo == True`, strictly excluded from authentic analytics).

## 2. Historical Market Trends & Cross-City Comparisons
- Compares ONLY observations sharing identical `canonical_product_id`, `normalized_unit`, `city_id` (for trends) or `observation_date` (for city comparison), and `price_kind`.
- Exact Decimal arithmetic (`ROUND_HALF_UP`):
  - `absolute_change = current_unit_price - previous_unit_price`
  - `percentage_change = (absolute_change / previous_unit_price) * 100`
  - Returns `available: false` (never `NaN` or `Infinity`) on zero or missing baseline.
- Missing dates are never interpolated; observation, publication, and retrieval timestamps remain distinct.

## 3. Personal Fixed-Quantity Grocery Basket Inflation
- Each `PersonalBasketVersion` freezes commodity quantities, normalized units, city, baseline date, and price kind immutably (`personal_baskets`, `personal_basket_versions`, `personal_basket_items`, migration `b1101_phase11_analytics`).
- Modifying quantities or commodities creates a new `version_number` without mutating historical baselines.
- Formula (integer-paisa storage + `Decimal` math):
  - `baseline_basket = sum(fixed_qty_i * baseline_unit_price_i)`
  - `current_basket = sum(fixed_qty_i * current_unit_price_i)`
  - `basket_index = (current_basket / baseline_basket) * 100`
  - `personal_inflation = basket_index - 100`
  - `item_pp_contribution_i = ((current_cost_i - baseline_cost_i) / baseline_basket) * 100`
- **Coverage Enforcement**: Full-basket inflation requires 100% comparable coverage. When coverage `< 100%`, `full_basket.available = false` and an optional clearly labeled `matched_subset` indicator is returned using strictly identical matched items in both periods.
- **CPI Disclaimer**: Always labeled as *Personal grocery basket inflation* — never *Pakistan CPI* or official national inflation.

## 4. Purchasing Power Distinction
- Price inflation (`(C - B) / B * 100`) and purchasing power reduction (`100 - (B / C * 100)`) are strictly distinguished (e.g., `PKR 5,000 → 5,500` yields **+10.00%** price inflation, **90.91%** purchasing power, and **9.09%** purchasing power loss).

## 5. Confirmed Spending, Opening Spending & Receipt Intelligence
- Counts ONLY `Purchase` rows with `confirmation_status == 'confirmed'`.
- `opening_spending_minor` is reported separately as `unallocated_historical_spending` and never fabricated into product categories or stores.
- Budget utilization preserves negative remaining balances and never clamps overspending at `100%`.
- HaqCheck discrepancy layers (`arithmetic`, `shelf_price`, `notified_price`) are reported separately and never summed or labeled as recovered money.
