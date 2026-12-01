# Rashan360 AI — Phase 6 Agent Tool Contracts (ADK-Ready for Phase 9)

All six functions in `backend/app/services/martcompare_service.py` are callable independently of HTTP endpoints, use explicit Pydantic inputs/outputs, carry zero global mutable household state, and require zero LLM calls:

1. `compare_products(request: ProductComparisonRequest, *, db, household_id, candidate_offers, reference_date) -> ProductComparisonResponse`
2. `compare_baskets(request: BasketComparisonRequest, *, db, household_id, candidate_offers, reference_date, persist) -> BasketComparisonResponse`
3. `calculate_package_requirements(offers: list[CandidateOffer], required_quantity: Decimal, required_unit: str) -> ItemPackagePlan`
4. `evaluate_offer_eligibility(offer: CandidateOffer, item_req: BasketItemRequest, *, city_id, ...) -> OfferEligibilityResult`
5. `generate_shopping_list(comparison: BasketComparisonResponse, strategy: str = "balanced") -> ShoppingListOut`
6. `get_comparison_explanation(comparison: BasketComparisonResponse) -> dict`

During Phase 9, Google ADK tools will wrap these exact functions, injecting the authenticated session's `household_id` server-side so the agent can never access another household's private quotations or saved comparisons.

## Phase 7 Rashan Rescue Tool Contracts (`backend/app/services/rashan_rescue_service.py`)
7. `get_household_state(db, household_id) -> dict`
8. `calculate_remaining_budget(budget, *, reference_date) -> BudgetSnapshot`
9. `calculate_daily_allowance(budget, *, reference_date) -> dict`
10. `calculate_net_requirements(requirements, pantry, *, reference_date) -> tuple[list[NetRequirementItem], list[str]]`
11. `optimize_grocery_basket(request, *, db, household_id, candidate_offers, reference_date, persist) -> RescuePlanResponse`
12. `analyze_budget_shortfall(budget_snapshot, essential_basket) -> ShortfallAnalysis`
13. `generate_alternative_scenarios(...) -> list[AlternativeScenario]`
14. `get_active_shopping_plan(db, household_id) -> RescuePlanResponse | None`
15. `save_confirmed_plan(db, *, household_id, plan_id, expected_version_id) -> RescuePlanResponse` *(requires explicit human approval)*
16. `record_confirmed_purchase(db, *, household_id, confirmed_total_minor, idempotency_key, ...) -> dict` *(requires explicit human confirmation)*


---

## Phase 8 HaqCheck 2.0 & Multimodal Extraction Tool Contracts (`backend/app/services/haqcheck/receipt_service.py`)

| Tool Function | Kind | Required Confirmation | Scope / Auth |
|---|---|---|---|
| `extract_receipt_image()` | READ-ONLY | Explicit external-AI consent (`consent_granted=True`) | Session-scoped (`household_id`) |
| `extract_shelf_price_image()` | READ-ONLY | Explicit external-AI consent (`consent_granted=True`) | Session-scoped (`household_id`) |
| `extract_kiryana_quotation_image()` | READ-ONLY | Explicit external-AI consent (`consent_granted=True`) | Session-scoped (`household_id`) |
| `normalize_receipt_items()` | READ-ONLY | None (never auto-confirms fuzzy matches) | Read-only catalog |
| `compare_shelf_and_receipt_prices()` | READ-ONLY | User confirmation of product/store/date compatibility | Deterministic |
| `check_applicable_notified_price()` | READ-ONLY | None (verified official rules only) | Read-only official rules |
| `compare_pbs_benchmark()` | READ-ONLY | None (statistical benchmark only; `obs_date <= receipt_date`) | Read-only PBS observations |
| `generate_evidence_report()` | READ-ONLY | Receipt must be audited first | Session-scoped (`household_id`) |
| `verify_confirmed_receipt()` | WRITE-AUDIT | Receipt must be `CONFIRMED` by user (zero budget impact) | Session-scoped + CSRF |
| `prepare_complaint_draft()` | WRITE-DRAFT | Receipt must be `AUDITED`; `draft_only`, never submitted | Session-scoped + CSRF |
| `link_confirmed_receipt_to_purchase()` | WRITE-LINK | Explicit user selection; zero additional budget deduction | Session-scoped + CSRF |
| `record_confirmed_receipt_purchase()` | WRITE-PURCHASE | Explicit user confirmation + `idempotency_key` (HTTP 409 on conflict) | Session-scoped + CSRF |
