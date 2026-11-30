# Rashan360 AI — Basket Cost Calculations, Eligibility & Strategies

## Cost Completeness States
- `COMPLETE_ESTIMATED_COST`: All items fulfilled, all required travel/delivery costs known, all offers unconditional.
- `CONDITIONAL_ESTIMATED_COST`: All items fulfilled and costed, but includes conditional offers (e.g. unknown stock or membership/coupon when explicitly permitted).
- `KNOWN_SUBTOTAL_ONLY`: All items fulfilled, but one or more required additional costs (`travel_cost` or `delivery_fee`) are unknown (`null`). Final total is returned as `null` — never assumed zero, and never ranked ahead of a known-total basket.
- `INCOMPLETE_BASKET`: One or more items have no eligible offer; line coverage percentage is reported (`fulfilled / requested * 100`), missing items are preserved, and savings are never calculated against incomplete baskets.

## Shopping Strategies
1. **Single Store**: Lowest estimated complete basket from one store/shop (or `NO_COMPLETE_SINGLE_STORE_BASKET` with partial alternatives).
2. **Multi-Store**: Lowest total estimated cost across up to `maximum_stores`, accounting for store activation costs, delivery fees, free-delivery thresholds, and minimum orders.
3. **Balanced**: Selects the fewest-store complete known-cost basket within `convenience_tolerance_minor` (default **PKR 100**) of the lowest-cost complete basket, breaking ties by lower cost then lower excess quantity.

## PBS Reference Basket
Calculated separately from authentic `PBS_AVERAGE` observations and explicitly labeled `"Estimated PBS benchmark basket"` — never selectable as a purchasable supermarket offer.
