# Rashan360 AI — Kiryana Quotation Validation & Financial Math Rules

## Price Basis Ambiguity Rule
Every quotation item carries an explicit `price_basis`:
- `TOTAL_FOR_QUANTITY`: `line_total_minor = quoted_price_minor`; `normalized_unit_price = line_total_minor / normalized_quantity`.
- `PRICE_PER_UNIT`: `line_total_minor = round(quoted_price_minor * quantity)`; `normalized_unit_price = line_total_minor / normalized_quantity`.
- `UNKNOWN`: `normalized_unit_price = None`, `needs_clarification = True`. Items with `UNKNOWN` price basis **block quotation confirmation** (`HTTP 422`) and are never used in comparisons.

Example: `"Cheeni 2kg 170"` has no explicit separator (`-`, `Rs`, `/kg`) and `quantity != 1`, so the parser marks `price_basis = UNKNOWN` and requires user clarification.

## Verified Precision Examples
- PKR 180 for 1 kg -> `180.0000 / kg`
- PKR 95 for 500 g -> `190.0000 / kg`
- PKR 1,650 for 3 L -> `550.0000 / L`
- PKR 300 for 12 eggs -> `25.0000 / unit`

## Validity & Freshness Policy
- If `validity_end` is supplied and `today > validity_end`: labeled `Expired quotation`.
- If `validity_end` is omitted: no expiry date is invented; labeled `Recently reported (validity unknown)` (<= 3 days), `Older quotation (validity unknown)` (4–14 days), or `Validity unknown (stale)` (> 14 days).
- Confirmed quotations are always labeled **"User-reported quotation"** / **"Confirmed by you"** and never presented as independently verified shop prices.
