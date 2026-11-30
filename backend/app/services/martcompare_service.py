"""Phase 6 MartCompare orchestration service and reusable ADK-ready agent tool contracts."""

from __future__ import annotations

import json
import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.models.catalog import CanonicalProduct, City, PrivateShopLabel, Retailer, Store
from app.models.planning import BasketComparison
from app.models.pricing import PriceObservation
from app.optimization.balanced_strategy import BalancedBasketOptimizer
from app.optimization.explanation import build_comparison_explanation
from app.optimization.models import (
    BasketComparisonRequest,
    BasketComparisonResponse,
    BasketItemRequest,
    CandidateOffer,
    ItemPackagePlan,
    OfferEligibilityResult,
    PbsBenchmarkItem,
    PbsReferenceBasket,
    ProductComparisonRequest,
    ProductComparisonResponse,
    ProductOfferComparisonItem,
    StoreCostAssumption,
)
from app.optimization.multi_store import MultiStoreOptimizer
from app.optimization.offer_filter import OfferEligibilityService
from app.optimization.package_calculator import PackageCalculator
from app.optimization.savings_calculator import SavingsCalculator
from app.optimization.single_store import SingleStoreOptimizer
from app.services.freshness_service import evaluate_freshness
from app.services.shopping_list_service import generate_shopping_list as _gen_shopping_list
from app.services.unit_converter import UnitConversionError, UnitConverter

_converter = UnitConverter()
_eligibility = OfferEligibilityService()
_pkg_calc = PackageCalculator()
_single_opt = SingleStoreOptimizer()
_multi_opt = MultiStoreOptimizer()
_balanced_opt = BalancedBasketOptimizer()
_savings_calc = SavingsCalculator()


def _deduplicate_items(items: list[BasketItemRequest]) -> list[BasketItemRequest]:
    """Merge duplicate product requirements with compatible units safely so totals never double-count."""
    merged: dict[tuple[str, str | None, bool], BasketItemRequest] = {}
    for it in items:
        key = (it.product_id, (it.preferred_brand or "").strip().lower() or None, it.allow_substitution)
        if key not in merged:
            merged[key] = it.model_copy(deep=True)
        else:
            existing = merged[key]
            c1 = _converter.to_canonical(existing.quantity, existing.unit)
            c2 = _converter.to_canonical(it.quantity, it.unit)
            if c1.normalized_unit != c2.normalized_unit:
                raise ValueError(
                    f"Conflicting unit dimensions for duplicate item '{it.product_id}'."
                )
            existing.quantity = c1.normalized_quantity + c2.normalized_quantity
            existing.unit = c1.normalized_unit
    return list(merged.values())


def load_candidate_offers_from_db(
    db: Session,
    *,
    product_ids: set[str],
    household_id: str | None,
) -> list[CandidateOffer]:
    """Load public RETAILER_ADVERTISED offers + authorized household's confirmed USER_REPORTED_QUOTATION offers."""
    # Public retailer offers (strictly non-demo, non-household)
    pub_rows = db.execute(
        select(PriceObservation, Store, Retailer)
        .outerjoin(Store, PriceObservation.optional_store_id == Store.id)
        .outerjoin(Retailer, Store.retailer_id == Retailer.id)
        .where(
            PriceObservation.canonical_product_id.in_(product_ids),
            PriceObservation.price_kind == "RETAILER_ADVERTISED",
            PriceObservation.is_demo.is_(False),
            PriceObservation.optional_household_id.is_(None),
        )
    ).all()

    offers: list[CandidateOffer] = []
    for obs, store, retailer in pub_rows:
        skey = store.id if store else f"source:{obs.data_source_id}"
        sname = store.branch_name if store else obs.data_source_id
        rname = retailer.name if retailer else obs.data_source_id
        offers.append(
            CandidateOffer(
                observation_id=obs.id,
                store_key=skey,
                store_name=sname,
                retailer_name=rname,
                city_id=obs.city_id,
                canonical_product_id=obs.canonical_product_id,
                original_product_name=obs.original_product_name or obs.canonical_product_id,
                brand_name=obs.brand_name,
                price_kind=obs.price_kind,
                amount_minor=obs.amount_minor,
                regular_amount_minor=obs.regular_amount_minor,
                promo_amount_minor=obs.promo_amount_minor,
                currency=obs.currency,
                package_quantity=obs.original_package_quantity,
                package_unit=obs.original_package_unit,
                normalized_quantity=obs.normalized_quantity,
                normalized_unit=obs.normalized_unit,
                normalized_unit_price=obs.normalized_unit_price,
                observation_date=obs.observation_date,
                validity_start=obs.validity_start,
                validity_end=obs.validity_end,
                availability_status=obs.availability_status,
                location_scope=obs.location_scope,
                verification_status=obs.verification_status,
                match_classification=obs.match_classification,
                is_membership_only=obs.is_membership_only,
                is_coupon_dependent=obs.is_coupon_dependent,
                minimum_quantity=obs.minimum_quantity,
                offer_conditions=obs.offer_conditions,
                source_reference=obs.source_reference,
                product_url=obs.product_url,
                is_private_quotation=False,
                quotation_confirmed=True,
                store_delivery_fee_minor=store.delivery_fee_minor if store else None,
                store_minimum_order_minor=store.minimum_order_minor if store else None,
                store_free_delivery_threshold_minor=store.free_delivery_threshold_minor if store else None,
            )
        )

    # Private confirmed quotations for the authorized household ONLY
    if household_id:
        priv_rows = db.execute(
            select(PriceObservation, PrivateShopLabel)
            .outerjoin(
                PrivateShopLabel,
                PriceObservation.optional_private_shop_label_id == PrivateShopLabel.id,
            )
            .where(
                PriceObservation.canonical_product_id.in_(product_ids),
                PriceObservation.price_kind == "USER_REPORTED_QUOTATION",
                PriceObservation.optional_household_id == household_id,
                PriceObservation.is_demo.is_(False),
            )
        ).all()
        for obs, shop in priv_rows:
            skey = f"private_shop:{shop.id}" if shop else f"private_obs:{obs.id}"
            sname = shop.shop_label if shop else "Private Kiryana"
            offers.append(
                CandidateOffer(
                    observation_id=obs.id,
                    store_key=skey,
                    store_name=sname,
                    retailer_name=f"{sname} (User-reported)",
                    city_id=obs.city_id,
                    canonical_product_id=obs.canonical_product_id,
                    original_product_name=obs.original_product_name or obs.canonical_product_id,
                    brand_name=obs.brand_name,
                    price_kind="USER_REPORTED_QUOTATION",
                    amount_minor=obs.amount_minor,
                    currency=obs.currency,
                    package_quantity=obs.original_package_quantity,
                    package_unit=obs.original_package_unit,
                    normalized_quantity=obs.normalized_quantity,
                    normalized_unit=obs.normalized_unit,
                    normalized_unit_price=obs.normalized_unit_price,
                    observation_date=obs.observation_date,
                    validity_end=obs.validity_end,
                    availability_status="unknown",
                    location_scope=obs.location_scope,
                    verification_status="user_reported",
                    match_classification=obs.match_classification,
                    source_reference=obs.source_reference,
                    is_private_quotation=True,
                    quotation_confirmed=True,
                )
            )
    return offers


def build_pbs_reference_basket(
    db: Session,
    *,
    city_id: str,
    normalized_items: list[tuple[str, Decimal, Decimal, str, str]],
) -> PbsReferenceBasket:
    """Build an optional statistical PBS reference basket (strictly separate from purchasable stores)."""
    bench_items: list[PbsBenchmarkItem] = []
    total_minor = 0

    for pid, _, norm_q, _, norm_u in normalized_items:
        obs = db.scalar(
            select(PriceObservation)
            .where(
                PriceObservation.canonical_product_id == pid,
                PriceObservation.city_id == city_id,
                PriceObservation.price_kind == "PBS_AVERAGE",
                PriceObservation.normalized_unit == norm_u,
                PriceObservation.is_demo.is_(False),
            )
            .order_by(PriceObservation.observation_date.desc())
            .limit(1)
        )
        if not obs:
            continue
        est_pkr = obs.normalized_unit_price * norm_q
        est_minor = int((est_pkr * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        total_minor += est_minor
        bench_items.append(
            PbsBenchmarkItem(
                product_id=pid,
                required_quantity=norm_q,
                normalized_unit=norm_u,
                pbs_avg_unit_price=obs.normalized_unit_price,
                estimated_reference_cost_minor=est_minor,
                observation_date=obs.observation_date,
                source_reference=obs.source_reference,
            )
        )

    return PbsReferenceBasket(
        city_id=city_id,
        covered_line_count=len(bench_items),
        requested_line_count=len(normalized_items),
        estimated_reference_total_minor=total_minor if bench_items else None,
        items=bench_items,
    )


# =====================================================================
# REUSABLE AGENT-CALLABLE TOOL FUNCTIONS (ADK-READY, PHASE 9 CONTRACT)
# =====================================================================


def evaluate_offer_eligibility(
    offer: CandidateOffer,
    item_req: BasketItemRequest,
    *,
    city_id: str,
    excluded_stores: set[str] | None = None,
    max_data_age_days: int = 14,
    allow_unknown_stock: bool = True,
    allow_conditional_offers: bool = False,
    allow_unverified_location: bool = False,
    reference_date: date | None = None,
) -> OfferEligibilityResult:
    """Agent tool contract: deterministically evaluate offer eligibility."""
    conv = _converter.to_canonical(item_req.quantity, item_req.unit)
    return _eligibility.evaluate(
        offer,
        item_req,
        city_id=city_id,
        required_normalized_unit=conv.normalized_unit,
        excluded_stores=excluded_stores,
        max_data_age_days=max_data_age_days,
        allow_unknown_stock=allow_unknown_stock,
        allow_conditional_offers=allow_conditional_offers,
        allow_unverified_location=allow_unverified_location,
        reference_date=reference_date,
    )


def calculate_package_requirements(
    offers: list[CandidateOffer],
    required_quantity: Decimal,
    required_unit: str,
) -> ItemPackagePlan:
    """Agent tool contract: compute optimal whole-package or mixed-package purchase plan."""
    conv = _converter.to_canonical(required_quantity, required_unit)
    paired = [(o, False) for o in offers]
    return _pkg_calc.optimize_mixed_packages(
        paired, conv.normalized_quantity, required_quantity, required_unit
    )


def compare_products(
    request: ProductComparisonRequest,
    *,
    db: Session | None = None,
    household_id: str | None = None,
    candidate_offers: list[CandidateOffer] | None = None,
    reference_date: date | None = None,
) -> ProductComparisonResponse:
    """Agent tool contract: compare compatible offers for a single grocery product."""
    conv = _converter.to_canonical(request.quantity, request.unit)
    item_req = BasketItemRequest(
        product_id=request.product_id,
        quantity=request.quantity,
        unit=request.unit,
        preferred_brand=request.preferred_brand,
        allow_substitution=request.allow_substitution,
    )

    pool = (
        candidate_offers
        if candidate_offers is not None
        else (
            load_candidate_offers_from_db(db, product_ids={request.product_id}, household_id=household_id)
            if db is not None
            else []
        )
    )

    compared: list[ProductOfferComparisonItem] = []
    excluded: list[OfferEligibilityResult] = []
    for off in pool:
        elig = _eligibility.evaluate(
            off,
            item_req,
            city_id=request.city_id,
            required_normalized_unit=conv.normalized_unit,
            max_data_age_days=request.max_data_age_days,
            allow_unknown_stock=request.allow_unknown_stock,
            allow_conditional_offers=request.allow_conditional_offers,
            reference_date=reference_date,
        )
        if elig.status in {"INELIGIBLE", "INSUFFICIENT_INFORMATION"}:
            excluded.append(elig)
            continue
        plan = _pkg_calc.calculate_single_offer(
            off,
            conv.normalized_quantity,
            request.quantity,
            request.unit,
            is_conditional=(elig.status == "CONDITIONAL"),
        )
        alloc = plan.allocations[0]
        compared.append(
            ProductOfferComparisonItem(
                observation_id=off.observation_id,
                store_name=off.store_name,
                retailer_name=off.retailer_name,
                original_product_name=off.original_product_name,
                brand_name=off.brand_name,
                source_type=off.price_kind,
                location_scope=off.location_scope,
                availability_status=off.availability_status,
                observation_date=off.observation_date,
                package_quantity=off.package_quantity,
                package_unit=off.package_unit,
                package_price_minor=off.amount_minor,
                normalized_unit=off.normalized_unit,
                normalized_unit_price=off.normalized_unit_price,
                required_packages=alloc.package_count,
                purchased_quantity=plan.purchased_quantity,
                excess_quantity=plan.excess_quantity,
                total_required_cost_minor=plan.total_cost_minor,
                eligibility_status=elig.status,
                offer_conditions=off.offer_conditions,
                source_reference=off.source_reference,
            )
        )

    sort_explanations = {
        "required_cost": "Sorted by actual total cost to purchase your required whole-package quantity (accounts for package sizing and excess).",
        "unit_price": "Sorted by normalized price per kg/L/unit (cheapest per-unit package may require buying more than needed).",
        "package_price": "Sorted by lowest shelf sticker price per single package.",
    }
    if request.sort_by == "unit_price":
        compared.sort(key=lambda x: (x.normalized_unit_price, x.total_required_cost_minor))
    elif request.sort_by == "package_price":
        compared.sort(key=lambda x: (x.package_price_minor, x.total_required_cost_minor))
    else:
        compared.sort(key=lambda x: (x.total_required_cost_minor, x.excess_quantity))

    pbs_unit: Decimal | None = None
    if db is not None:
        pbs_obs = db.scalar(
            select(PriceObservation)
            .where(
                PriceObservation.canonical_product_id == request.product_id,
                PriceObservation.city_id == request.city_id,
                PriceObservation.price_kind == "PBS_AVERAGE",
                PriceObservation.normalized_unit == conv.normalized_unit,
                PriceObservation.is_demo.is_(False),
            )
            .order_by(PriceObservation.observation_date.desc())
            .limit(1)
        )
        if pbs_obs:
            pbs_unit = pbs_obs.normalized_unit_price

    return ProductComparisonResponse(
        city_id=request.city_id,
        product_id=request.product_id,
        required_quantity=request.quantity,
        required_unit=request.unit,
        sort_by=request.sort_by,
        sort_explanation=sort_explanations[request.sort_by],
        offers=compared,
        excluded_offers=excluded,
        pbs_reference_unit_price=pbs_unit,
    )


def compare_baskets(
    request: BasketComparisonRequest,
    *,
    db: Session | None = None,
    household_id: str | None = None,
    candidate_offers: list[CandidateOffer] | None = None,
    reference_date: date | None = None,
    persist: bool = False,
) -> BasketComparisonResponse:
    """Agent tool contract: deterministic single-store, multi-store, and balanced basket comparison."""
    deduped_items = _deduplicate_items(request.items)

    # Validate city & products when DB is attached
    if db is not None:
        if db.get(City, request.city_id) is None:
            raise ValueError(f"Unknown city_id '{request.city_id}'.")
        for it in deduped_items:
            if db.get(CanonicalProduct, it.product_id) is None:
                raise ValueError(f"Unknown product_id '{it.product_id}'.")

    normalized_items: list[tuple[str, Decimal, Decimal, str, str]] = []
    req_by_pid: dict[str, BasketItemRequest] = {}
    for it in deduped_items:
        try:
            conv = _converter.to_canonical(it.quantity, it.unit)
        except UnitConversionError as exc:
            raise ValueError(f"Invalid unit for '{it.product_id}': {exc}") from exc
        normalized_items.append(
            (it.product_id, it.quantity, conv.normalized_quantity, it.unit, conv.normalized_unit)
        )
        req_by_pid[it.product_id] = it

    product_ids = {it.product_id for it in deduped_items}
    pool = (
        candidate_offers
        if candidate_offers is not None
        else (
            load_candidate_offers_from_db(db, product_ids=product_ids, household_id=household_id)
            if db is not None
            else []
        )
    )

    excluded_stores = set(request.excluded_stores)
    eligible_by_product: dict[str, list[tuple[CandidateOffer, bool]]] = {pid: [] for pid in product_ids}
    excluded_counts: dict[str, int] = {}
    used_obs_ids: set[str] = set()
    obs_dates: list[date] = []

    for off in pool:
        if off.canonical_product_id not in req_by_pid:
            continue
        item_req = req_by_pid[off.canonical_product_id]
        norm_u = next(nu for pid, _, _, _, nu in normalized_items if pid == off.canonical_product_id)
        elig = _eligibility.evaluate(
            off,
            item_req,
            city_id=request.city_id,
            required_normalized_unit=norm_u,
            excluded_stores=excluded_stores,
            max_data_age_days=request.max_data_age_days,
            allow_unknown_stock=request.allow_unknown_stock,
            allow_conditional_offers=request.allow_conditional_offers,
            allow_unverified_location=request.allow_unverified_location,
            reference_date=reference_date,
        )
        if elig.status in {"INELIGIBLE", "INSUFFICIENT_INFORMATION"}:
            for code in elig.reason_codes:
                excluded_counts[code] = excluded_counts.get(code, 0) + 1
            continue
        eligible_by_product[off.canonical_product_id].append((off, elig.status == "CONDITIONAL"))
        used_obs_ids.add(off.observation_id)
        obs_dates.append(off.observation_date)

    assumptions_by_store: dict[str, StoreCostAssumption] = {
        a.store_key: a for a in request.store_cost_assumptions
    }

    best_single, all_single = _single_opt.optimize(
        request, normalized_items, eligible_by_product, assumptions_by_store
    )
    best_multi, all_multi = _multi_opt.optimize(
        request, normalized_items, eligible_by_product, assumptions_by_store
    )

    # Combine all evaluated single + multi candidates for balanced selection
    combined_candidates = [*all_single, *all_multi]
    balanced = _balanced_opt.select_balanced(
        all_candidates=combined_candidates,
        best_multi=best_multi,
        convenience_tolerance_minor=request.convenience_tolerance_minor,
    )

    # Calculate comparable savings against best complete single-store baseline
    if best_single.coverage.is_complete_basket and best_single.estimated_total_minor is not None:
        best_multi.savings_vs_baseline = _savings_calc.calculate(
            baseline=best_single,
            alternative=best_multi,
            baseline_label=f"Best single store ({best_single.stores[0].store_name})",
        )
        balanced.savings_vs_baseline = _savings_calc.calculate(
            baseline=best_single,
            alternative=balanced,
            baseline_label=f"Best single store ({best_single.stores[0].store_name})",
        )

    pbs_ref = (
        build_pbs_reference_basket(db, city_id=request.city_id, normalized_items=normalized_items)
        if db is not None
        else None
    )

    latest_date = max(obs_dates) if obs_dates else None
    freshness = evaluate_freshness(latest_date, reference_date=reference_date) if latest_date else "unavailable"

    rec_strategy = None
    if balanced.coverage.is_complete_basket and balanced.estimated_total_minor is not None:
        rec_strategy = "balanced"
    elif best_multi.coverage.is_complete_basket and best_multi.estimated_total_minor is not None:
        rec_strategy = "multi_store"
    elif best_single.coverage.is_complete_basket and best_single.estimated_total_minor is not None:
        rec_strategy = "single_store"

    comp_id = str(uuid.uuid4())
    now = utcnow()
    response = BasketComparisonResponse(
        comparison_id=comp_id,
        created_at=now,
        city_id=request.city_id,
        data_freshness=freshness,
        request_snapshot=request,
        price_observation_ids=sorted(used_obs_ids),
        single_store=best_single,
        single_store_alternatives=all_single[:5],
        multi_store=best_multi,
        balanced=balanced,
        pbs_reference_basket=pbs_ref,
        excluded_offer_summary=excluded_counts,
        recommended_strategy=rec_strategy,
    )

    if persist and db is not None and household_id is not None:
        db.add(
            BasketComparison(
                id=comp_id,
                household_id=household_id,
                city_id=request.city_id,
                request_snapshot_json=request.model_dump_json(),
                price_snapshot_ids_json=json.dumps(sorted(used_obs_ids)),
                result_json=response.model_dump_json(),
                selected_strategy=rec_strategy,
                data_freshness=freshness,
                created_at=now,
            )
        )
        db.commit()

    return response


def generate_shopping_list(
    comparison: BasketComparisonResponse,
    strategy: str = "balanced",
):
    """Agent tool contract: generate a store-grouped shopping list from a comparison result."""
    return _gen_shopping_list(comparison, strategy=strategy)


def get_comparison_explanation(comparison: BasketComparisonResponse) -> dict:
    """Agent tool contract: generate deterministic explanation for a basket comparison."""
    return build_comparison_explanation(comparison)
