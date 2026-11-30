# Rashan360 AI — Phase 6 Agent Tool Contracts (ADK-Ready for Phase 9)

All six functions in `backend/app/services/martcompare_service.py` are callable independently of HTTP endpoints, use explicit Pydantic inputs/outputs, carry zero global mutable household state, and require zero LLM calls:

1. `compare_products(request: ProductComparisonRequest, *, db, household_id, candidate_offers, reference_date) -> ProductComparisonResponse`
2. `compare_baskets(request: BasketComparisonRequest, *, db, household_id, candidate_offers, reference_date, persist) -> BasketComparisonResponse`
3. `calculate_package_requirements(offers: list[CandidateOffer], required_quantity: Decimal, required_unit: str) -> ItemPackagePlan`
4. `evaluate_offer_eligibility(offer: CandidateOffer, item_req: BasketItemRequest, *, city_id, ...) -> OfferEligibilityResult`
5. `generate_shopping_list(comparison: BasketComparisonResponse, strategy: str = "balanced") -> ShoppingListOut`
6. `get_comparison_explanation(comparison: BasketComparisonResponse) -> dict`

During Phase 9, Google ADK tools will wrap these exact functions, injecting the authenticated session's `household_id` server-side so the agent can never access another household's private quotations or saved comparisons.
