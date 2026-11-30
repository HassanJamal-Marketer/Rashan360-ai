"""Phase 6 MartCompare basket & product comparison, snapshot history, refresh, and shopping-list endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.household import Household
from app.models.planning import BasketComparison
from app.optimization.models import (
    BasketComparisonRequest,
    BasketComparisonResponse,
    ProductComparisonRequest,
    ProductComparisonResponse,
    ShoppingListOut,
)
from app.security.session import get_current_household, get_db
from app.services.martcompare_service import (
    compare_baskets,
    compare_products,
    generate_shopping_list,
    get_comparison_explanation,
)

router = APIRouter(prefix="/compare", tags=["compare"])


class ComparisonHistorySummaryOut(BaseModel):
    comparison_id: str
    city_id: str
    selected_strategy: str | None = None
    data_freshness: str
    item_count: int
    estimated_total_minor: int | None = None
    created_at: datetime


class ShoppingListRequestIn(BaseModel):
    strategy: Literal["single_store", "multi_store", "balanced"] = "balanced"


@router.post("/products", response_model=ProductComparisonResponse)
def compare_single_product(
    payload: ProductComparisonRequest,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> ProductComparisonResponse:
    try:
        return compare_products(payload, db=db, household_id=household.id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.post("/baskets", response_model=BasketComparisonResponse, status_code=status.HTTP_201_CREATED)
def run_basket_comparison(
    payload: BasketComparisonRequest,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> BasketComparisonResponse:
    try:
        return compare_baskets(
            payload,
            db=db,
            household_id=household.id,
            persist=True,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("/history", response_model=list[ComparisonHistorySummaryOut])
def list_comparison_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[ComparisonHistorySummaryOut]:
    rows = list(
        db.scalars(
            select(BasketComparison)
            .where(BasketComparison.household_id == household.id)
            .order_by(BasketComparison.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    out: list[ComparisonHistorySummaryOut] = []
    for row in rows:
        parsed = BasketComparisonResponse.model_validate_json(row.result_json)
        est = parsed.balanced.estimated_total_minor
        out.append(
            ComparisonHistorySummaryOut(
                comparison_id=row.id,
                city_id=row.city_id,
                selected_strategy=row.selected_strategy,
                data_freshness=row.data_freshness,
                item_count=len(parsed.request_snapshot.items),
                estimated_total_minor=est,
                created_at=row.created_at,
            )
        )
    return out


def _load_authorized_comparison(
    db: Session,
    comparison_id: str,
    household_id: str,
) -> tuple[BasketComparison, BasketComparisonResponse]:
    row = db.scalar(
        select(BasketComparison).where(
            BasketComparison.id == comparison_id,
            BasketComparison.household_id == household_id,
        )
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comparison not found.",
        )
    return row, BasketComparisonResponse.model_validate_json(row.result_json)


@router.get("/{comparison_id}", response_model=BasketComparisonResponse)
def get_saved_comparison(
    comparison_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> BasketComparisonResponse:
    _, parsed = _load_authorized_comparison(db, comparison_id, household.id)
    return parsed


@router.post("/{comparison_id}/refresh", response_model=BasketComparisonResponse, status_code=status.HTTP_201_CREATED)
def refresh_saved_comparison(
    comparison_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> BasketComparisonResponse:
    """Recalculate using currently eligible prices, saving a NEW snapshot without mutating the original."""
    row, _ = _load_authorized_comparison(db, comparison_id, household.id)
    original_req = BasketComparisonRequest.model_validate_json(row.request_snapshot_json)
    return compare_baskets(
        original_req,
        db=db,
        household_id=household.id,
        persist=True,
    )


@router.post("/{comparison_id}/shopping-list", response_model=ShoppingListOut)
def create_shopping_list_from_comparison(
    comparison_id: str,
    payload: ShoppingListRequestIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> ShoppingListOut:
    _, parsed = _load_authorized_comparison(db, comparison_id, household.id)
    try:
        return generate_shopping_list(parsed, strategy=payload.strategy)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("/{comparison_id}/explanation")
def get_saved_comparison_explanation(
    comparison_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict:
    _, parsed = _load_authorized_comparison(db, comparison_id, household.id)
    return get_comparison_explanation(parsed)
