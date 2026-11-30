# Rashan360 AI — Phase 6 MartCompare Engine & Optimization Documentation

## 1. Architecture (`backend/app/optimization/` + `backend/app/services/`)
- `models.py`: Typed Pydantic contracts, solver bounds (`MAX_BASKET_ITEMS=40`, `MAX_CANDIDATE_OFFERS_PER_PRODUCT=25`, `MAX_CANDIDATE_STORES=12`, `MAX_STORE_SUBSETS=1000`, `MAX_DP_STATES=20000`, `DEFAULT_SOLVER_TIMEOUT_SECONDS=2.0`, `DEFAULT_CONVENIENCE_TOLERANCE_MINOR=10000` [PKR 100]).
- `offer_filter.py`: `OfferEligibilityService` returning `ELIGIBLE`, `CONDITIONAL`, `INELIGIBLE`, or `INSUFFICIENT_INFORMATION` with machine-readable reason codes (`WRONG_CITY`, `INCOMPATIBLE_PRODUCT`, `UNKNOWN_PACKAGE_SIZE`, `EXPIRED_OFFER`, `FUTURE_OFFER`, `OUT_OF_STOCK`, `UNKNOWN_STOCK`, `MEMBERSHIP_REQUIRED`, `COUPON_REQUIRED`, `STALE_PRICE`, `LOCATION_UNVERIFIED`, `UNCONFIRMED_QUOTATION`, `BRAND_NOT_ALLOWED`, `BENCHMARK_NOT_PURCHASABLE`).
- `package_calculator.py`: Exact integer-scaled whole-package ceiling (`ceil(required / pkg_qty)`) and exact bounded Dynamic Programming for mixed package sizes (e.g., 3 kg sugar from `{1kg @ 180, 2kg @ 330, 5kg @ 800}` -> `1 x 2kg + 1 x 1kg = PKR 510`).
- `cost_calculator.py`: `ShoppingCostCalculator` for `IN_STORE`, `DELIVERY`, and `MIXED` shopping methods. Never turns unknown fees into zero; enforces verified `minimum_order_minor` and `free_delivery_threshold_minor`.
- `single_store.py`, `multi_store.py`, `balanced_strategy.py`: Exact store-subset enumeration (`1 <= |S| <= maximum_stores`) with store activation costs, strict ranking (complete + known total > unknown total > incomplete), and transparent convenience-tolerance balancing.
- `savings_calculator.py`: Calculates savings ONLY between comparable complete baskets with known totals; never adds estimated savings to household budget.
- `explanation.py`: Deterministic structured explanations derived strictly from calculated results.
- `martcompare_service.py` & `shopping_list_service.py`: Reusable ADK-ready service functions + immutable `BasketComparison` snapshot persistence (`b601_phase6_comparisons`).
