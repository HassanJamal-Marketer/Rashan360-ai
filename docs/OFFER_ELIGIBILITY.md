# Rashan360 AI — Offer Eligibility Policy (`OfferEligibilityService`)

Every candidate offer is deterministically classified into `ELIGIBLE`, `CONDITIONAL`, `INELIGIBLE`, or `INSUFFICIENT_INFORMATION` with machine-readable reason codes:
- `BENCHMARK_NOT_PURCHASABLE`: PBS (`PBS_MINIMUM`/`PBS_AVERAGE`/`PBS_MAXIMUM`) and `NOTIFIED_MAXIMUM` are strictly statistical/regulatory references, never purchasable supermarket offers.
- `UNCONFIRMED_QUOTATION`: Draft or review-required Kiryana quotations are excluded until explicitly confirmed by the household.
- `WRONG_CITY` & `LOCATION_UNVERIFIED`: Enforces geographic isolation; Lahore delivery prices are never silently mapped to Sargodha.
- `INCOMPATIBLE_PRODUCT` & `BRAND_NOT_ALLOWED`: Respects Phase 3 `ProductMatcher` formulation guards and user brand preferences.
- `EXPIRED_OFFER`, `FUTURE_OFFER`, `STALE_PRICE`: Excludes expired/future promotions and observations older than `max_data_age_days`.
- `OUT_OF_STOCK`, `UNKNOWN_STOCK`, `MEMBERSHIP_REQUIRED`, `COUPON_REQUIRED`: Excludes unavailable items and marks conditional offers explicitly.
