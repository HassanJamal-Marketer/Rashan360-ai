# Rashan360 AI — Phase 7 Rashan Rescue Engine

## Architecture (`backend/app/optimization/rescue/` + `backend/app/services/rashan_rescue_service.py`)
- `models.py`: Typed Pydantic contracts for `BudgetInput`, `ReserveConfig`, `BudgetSnapshot`, `PantryItemInput`, `RescueRequirementInput` (`ESSENTIAL`/`IMPORTANT`/`OPTIONAL`), `NetRequirementItem`, `CashFlowProjection`, `ShortfallAnalysis`, `AlternativeScenario`, `RescueOptimizeRequest`, `RescuePlanResponse`.
- `budget_calculator.py`: Deterministic Asia/Karachi salary-cycle math in integer paisa (`remaining = allocated + adj - opening - purchases`; `available = remaining - reserve`; `max_affordable = max(0, available)`; zero-safe `daily_allowance` & `daily_spendable`).
- `pantry_allocator.py`: Priority-ordered (`ESSENTIAL -> IMPORTANT -> OPTIONAL`), expiry-aware, non-duplicating pantry deduction. Never mutates actual pantry records during planning.
- `budget_optimizer.py`: Reuses MartCompare's exact whole/mixed-package DP + store-subset enumeration (`compare_baskets()`). Protects essential minimums first, then optimizes `IMPORTANT` and `OPTIONAL` items via exact subset enumeration (up to 8 optional items) or priority-ordered fallback.
- `shortfall_analyzer.py`: Distinguishes `BUDGET_SHORTFALL`, `MISSING_OFFERS`, `UNKNOWN_COSTS`, and `MIXED`, computing hypothetical reserve-release shortfall without ever auto-releasing funds.
- `scenario_generator.py`: Generates distinct calculated scenarios (lowest-cost multi-store, convenience single-store, hypothetical reserve release, compatible brand substitutions — all requiring explicit user approval).
- `rashan_rescue_service.py` & `api/v1/planner.py`: Immutable `ShoppingPlan` / `ShoppingPlanVersion` persistence (`b701_phase7_rashan_rescue`), human approval (never deducts budget), idempotent confirmed purchase accounting, and 10 ADK-ready tool contracts.
