# Rashan360 AI — Shopping Strategies Guide

1. **Single Store (`SingleStoreOptimizer`)**: Evaluates every eligible store independently, checking whole-package quantities, minimum order requirements, and additional costs. If no store fulfills 100% of items, returns `NO_COMPLETE_SINGLE_STORE_BASKET` alongside partial alternatives with explicit line coverage percentages.
2. **Multi-Store (`MultiStoreOptimizer`)**: Exact bounded store-subset enumeration over `1 <= |S| <= maximum_stores`, assigning items to minimize total grocery + store activation costs (`travel_cost` / `delivery_fee` / `free_delivery_threshold`).
3. **Balanced (`BalancedBasketOptimizer`)**: Selects the fewest-store complete known-cost basket within `convenience_tolerance_minor` (default **PKR 100**) of the lowest-cost complete basket, breaking ties by lower cost then lower excess quantity.
