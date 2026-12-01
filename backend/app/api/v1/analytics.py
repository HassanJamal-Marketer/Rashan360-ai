"""Phase 11 PricePulse, Personal Inflation & Household Spending Analytics API endpoints.

Security:
- Market endpoints (/analytics/market/*) serve public authentic PBS/retail statistical data only.
- Household analytics (/analytics/baskets*, /analytics/spending, /analytics/budget,
  /analytics/purchasing-power, /analytics/insights) are strictly session-scoped via get_current_household.
- CSRF enforced automatically on all POST endpoints.
- Bounded query parameters and strict Pydantic validation throughout.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.household import Household
from app.security.session import get_current_household, get_db
from app.services.analytics.basket_index import (
    add_personal_basket_version,
    calculate_personal_basket_history,
    calculate_personal_basket_index,
    create_personal_basket,
    get_personal_basket_detail,
    list_personal_baskets,
)
from app.services.analytics.city_comparison import compare_city_prices
from app.services.analytics.market_trends import get_market_movers, get_market_price_trends
from app.services.analytics.purchasing_power import calculate_purchasing_power
from app.services.analytics.spending_analytics import (
    generate_household_insights,
    get_confirmed_spending_summary,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


class BasketItemIn(BaseModel):
    canonical_product_id: str = Field(..., min_length=1, max_length=64)
    specification: str | None = Field(default=None, max_length=160)
    fixed_quantity: Decimal = Field(..., gt=0, le=10000)
    normalized_unit: str = Field(..., pattern="^(kg|L|unit)$")


class CreatePersonalBasketIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    city_id: str = Field(..., min_length=1, max_length=64)
    baseline_date: date
    price_source_type: str = Field(default="pbs_spi", max_length=48)
    price_kind: str = Field(
        default="PBS_AVERAGE",
        pattern="^(PBS_MINIMUM|PBS_AVERAGE|PBS_MAXIMUM|RETAILER_ADVERTISED|USER_REPORTED_QUOTATION|USER_CONFIRMED_RECEIPT|NOTIFIED_MAXIMUM)$",
    )
    change_note: str | None = Field(default="Initial basket composition", max_length=255)
    items: list[BasketItemIn] = Field(..., min_length=1, max_length=40)


class AddBasketVersionIn(BaseModel):
    baseline_date: date
    city_id: str | None = Field(default=None, max_length=64)
    price_source_type: str | None = Field(default=None, max_length=48)
    price_kind: str | None = Field(
        default=None,
        pattern="^(PBS_MINIMUM|PBS_AVERAGE|PBS_MAXIMUM|RETAILER_ADVERTISED|USER_REPORTED_QUOTATION|USER_CONFIRMED_RECEIPT|NOTIFIED_MAXIMUM)$",
    )
    change_note: str | None = Field(default="Updated basket composition", max_length=255)
    items: list[BasketItemIn] = Field(..., min_length=1, max_length=40)


# ---------------------------------------------------------------------------
# PUBLIC MARKET ANALYTICS (Authentic PBS / Market Data Only)
# ---------------------------------------------------------------------------
@router.get("/market/trends")
def market_trends_endpoint(
    city_id: str = Query(default="lahore", min_length=1, max_length=64),
    product_id: str = Query(default="wheat_flour", min_length=1, max_length=64),
    price_kind: str = Query(default="PBS_AVERAGE", max_length=32),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date cannot be after end_date.",
        )
    return get_market_price_trends(
        db,
        city_id=city_id,
        product_id=product_id,
        price_kind=price_kind,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/market/movers")
def market_movers_endpoint(
    city_id: str = Query(default="lahore", min_length=1, max_length=64),
    price_kind: str = Query(default="PBS_AVERAGE", max_length=32),
    baseline_date: date | None = Query(default=None),
    current_date: date | None = Query(default=None),
    limit: int = Query(default=8, ge=1, le=25),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_market_movers(
        db,
        city_id=city_id,
        price_kind=price_kind,
        baseline_date=baseline_date,
        current_date=current_date,
        limit=limit,
    )


@router.get("/market/cities")
def market_cities_comparison_endpoint(
    product_id: str = Query(default="white_sugar", min_length=1, max_length=64),
    reference_city_id: str = Query(default="lahore", min_length=1, max_length=64),
    price_kind: str = Query(default="PBS_AVERAGE", max_length=32),
    observation_date: date | None = Query(default=None),
    cities: str | None = Query(default=None, description="Optional comma-separated city IDs"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    city_list = [c.strip() for c in cities.split(",") if c.strip()][:25] if cities else None
    return compare_city_prices(
        db,
        product_id=product_id,
        reference_city_id=reference_city_id,
        price_kind=price_kind,
        observation_date=observation_date,
        city_ids=city_list,
    )


# ---------------------------------------------------------------------------
# PRIVATE HOUSEHOLD PERSONAL BASKETS & INFLATION (Session-Scoped)
# ---------------------------------------------------------------------------
@router.get("/baskets")
def list_baskets_endpoint(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return list_personal_baskets(db, household_id=household.id)


@router.post("/baskets", status_code=status.HTTP_201_CREATED)
def create_basket_endpoint(
    body: CreatePersonalBasketIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return create_personal_basket(
        db,
        household_id=household.id,
        name=body.name,
        city_id=body.city_id,
        baseline_date=body.baseline_date,
        price_source_type=body.price_source_type,
        price_kind=body.price_kind,
        change_note=body.change_note,
        items=[it.model_dump() for it in body.items],
    )


@router.get("/baskets/{basket_id}")
def get_basket_endpoint(
    basket_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_personal_basket_detail(db, household_id=household.id, basket_id=basket_id)


@router.post("/baskets/{basket_id}/versions", status_code=status.HTTP_201_CREATED)
def add_basket_version_endpoint(
    basket_id: str,
    body: AddBasketVersionIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return add_personal_basket_version(
        db,
        household_id=household.id,
        basket_id=basket_id,
        baseline_date=body.baseline_date,
        city_id=body.city_id,
        price_source_type=body.price_source_type,
        price_kind=body.price_kind,
        change_note=body.change_note,
        items=[it.model_dump() for it in body.items],
    )


@router.get("/baskets/{basket_id}/index")
def get_basket_index_endpoint(
    basket_id: str,
    version_id: str | None = Query(default=None),
    current_date: date | None = Query(default=None),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return calculate_personal_basket_index(
        db,
        household_id=household.id,
        basket_id=basket_id,
        version_id=version_id,
        current_date=current_date,
    )


@router.get("/baskets/{basket_id}/history")
def get_basket_history_endpoint(
    basket_id: str,
    version_id: str | None = Query(default=None),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return calculate_personal_basket_history(
        db,
        household_id=household.id,
        basket_id=basket_id,
        version_id=version_id,
    )


@router.get("/baskets/{basket_id}/contributions")
def get_basket_contributions_endpoint(
    basket_id: str,
    version_id: str | None = Query(default=None),
    current_date: date | None = Query(default=None),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = calculate_personal_basket_index(
        db,
        household_id=household.id,
        basket_id=basket_id,
        version_id=version_id,
        current_date=current_date,
    )
    return {
        "basket_id": res["basket_id"],
        "version_id": res["version_id"],
        "baseline_date": res["baseline_date"],
        "current_date": res["current_date"],
        "coverage": res["coverage"],
        "contributions": res["contributions"],
        "methodology_disclaimer": res["methodology_disclaimer"],
    }


# ---------------------------------------------------------------------------
# PRIVATE HOUSEHOLD SPENDING, BUDGET, PURCHASING POWER & INSIGHTS
# ---------------------------------------------------------------------------
@router.get("/spending")
def spending_analytics_endpoint(
    budget_cycle_id: str | None = Query(default=None),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_confirmed_spending_summary(
        db,
        household_id=household.id,
        budget_cycle_id=budget_cycle_id,
    )


@router.get("/budget")
def budget_utilization_endpoint(
    budget_cycle_id: str | None = Query(default=None),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    summary = get_confirmed_spending_summary(
        db,
        household_id=household.id,
        budget_cycle_id=budget_cycle_id,
    )
    return {
        "has_active_cycle": summary["has_active_cycle"],
        "budget_cycle_id": summary["budget_cycle_id"],
        "budget_utilization": summary["budget_utilization"],
        "spending_pace": summary["spending_pace"],
        "future_projection": summary["future_projection"],
        "savings_intelligence": summary["savings_intelligence"],
    }


@router.get("/purchasing-power")
def purchasing_power_endpoint(
    basket_id: str | None = Query(default=None),
    baseline_minor: int | None = Query(default=None, ge=0, le=100_000_000),
    current_minor: int | None = Query(default=None, ge=0, le=100_000_000),
    fixed_budget_minor: int | None = Query(default=None, ge=0, le=100_000_000),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if baseline_minor is not None and current_minor is not None:
        return calculate_purchasing_power(
            baseline_basket_minor=baseline_minor,
            current_basket_minor=current_minor,
            fixed_budget_minor=fixed_budget_minor,
        )
    target_basket_id = basket_id
    if not target_basket_id:
        baskets = list_personal_baskets(db, household_id=household.id)
        if not baskets:
            return {
                "available": False,
                "note": "Create a personal grocery basket first to compute household purchasing power.",
            }
        target_basket_id = baskets[0]["id"]
    idx = calculate_personal_basket_index(db, household_id=household.id, basket_id=target_basket_id)
    if idx["full_basket"]["available"]:
        return {
            "basket_id": idx["basket_id"],
            "basket_name": idx["basket_name"],
            "coverage": idx["coverage"],
            **idx["full_basket"]["purchasing_power"],
        }
    return {
        "available": False,
        "basket_id": idx["basket_id"],
        "coverage": idx["coverage"],
        "matched_subset_purchasing_power": (
            idx["matched_subset"]["purchasing_power"] if idx["matched_subset"] else None
        ),
        "note": "Full-basket purchasing power is unavailable due to incomplete comparable coverage.",
    }


@router.get("/insights")
def household_insights_endpoint(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return generate_household_insights(db, household_id=household.id)
