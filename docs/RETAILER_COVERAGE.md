# Rashan360 AI — Verified Retailer & Location Coverage

| Retailer | City | Store / Hub | Location Verification Status | Delivery / Fee Policy | Live Prices |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **Avenzo** | Lahore | Avenzo Lahore Delivery | `online_delivery_verified` (`DELIVERY_AREA_VERIFIED`) | Free in DHA Phase 6/8 & within 5 km, or Lahore orders PKR 3,000+; other areas checkout-dependent (never assumed PKR 0) | **42** |
| **METRO Pakistan** | Lahore | Airport, Model Town, Thokar, Ravi Stores | `physical_branch_verified` (`https://www.metro.pk/stores`) | Physical branches verified; prices via authorized manual import only | 0 |
| **Al-Fatah** | — | Candidate (not integrated) | `candidate_not_integrated` | Storefront rate-limited (`429`); manual import only | 0 |
| **Carrefour Pakistan** | — | Candidate (not integrated) | `candidate_not_integrated` | Restricted `robots.txt`; manual import only | 0 |

## Cross-City Non-Substitution Policy
- Avenzo Lahore delivery prices are strictly scoped to `city_id = lahore` and `location_scope = DELIVERY_AREA_VERIFIED`.
- Selecting Sargodha (or any other city without verified retailer coverage) returns `0` retailer prices rather than silently substituting Lahore prices.
