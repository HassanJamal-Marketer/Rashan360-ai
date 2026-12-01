"""Phase 7 Rashan Rescue Planner REST API endpoints (session-isolated, CSRF-protected)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.models.household import Household
from app.models.planning import ShoppingPlan, ShoppingPlanVersion
from app.optimization.models import ShoppingListOut
from app.optimization.rescue.models import (
    AlternativeScenario,
    NetRequirementItem,
    PantryItemInput,
    RescueOptimizeRequest,
    RescuePlanResponse,
    RescueRequirementInput,
)
from app.security.session import get_current_household, get_db
from app.services.rashan_rescue_service import (
    calculate_net_requirements,
    generate_plan_shopping_list,
    get_active_shopping_plan,
    get_household_state,
    optimize_grocery_basket,
    save_confirmed_plan,
)

router = APIRouter(prefix="/planner", tags=["planner"])


class RequirementsPreviewIn(BaseModel):
    pantry: list[PantryItemInput] = Field(default_factory=list)
    requirements: list[RescueRequirementInput] = Field(..., min_length=1, max_length=40)


class RequirementsPreviewOut(BaseModel):
    net_requirements: list[NetRequirementItem]
    pantry_warnings: list[str]


class PlanConfirmIn(BaseModel):
    expected_version_id: str | None = None


class PlanHistorySummaryOut(BaseModel):
    plan_id: str
    plan_version_id: str
    version_number: int
    plan_status: str
    approval_status: str
    affordability_status: str
    completeness_status: str
    estimated_total_minor: int
    protected_reserve_minor: int
    shortfall_minor: int
    needs_review: bool
    created_at: datetime


@router.get("/state")
def planner_household_state(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict:
    return get_household_state(db, household.id)


@router.post("/requirements-preview", response_model=RequirementsPreviewOut)
def preview_net_requirements(
    payload: RequirementsPreviewIn,
    household: Household = Depends(get_current_household),
) -> RequirementsPreviewOut:
    _ = household
    try:
        net_reqs, warnings = calculate_net_requirements(payload.requirements, payload.pantry)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return RequirementsPreviewOut(net_requirements=net_reqs, pantry_warnings=warnings)


@router.post("/optimize", response_model=RescuePlanResponse, status_code=status.HTTP_201_CREATED)
def optimize_plan(
    payload: RescueOptimizeRequest,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> RescuePlanResponse:
    try:
        return optimize_grocery_basket(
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


@router.get("/active", response_model=RescuePlanResponse | None)
def active_plan(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> RescuePlanResponse | None:
    return get_active_shopping_plan(db, household.id)


@router.get("/history", response_model=list[PlanHistorySummaryOut])
def planner_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[PlanHistorySummaryOut]:
    plans = list(
        db.scalars(
            select(ShoppingPlan)
            .where(ShoppingPlan.household_id == household.id)
            .order_by(ShoppingPlan.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    out: list[PlanHistorySummaryOut] = []
    for sp in plans:
        if not sp.active_version_id:
            continue
        spv = db.get(ShoppingPlanVersion, sp.active_version_id)
        if not spv:
            continue
        out.append(
            PlanHistorySummaryOut(
                plan_id=sp.id,
                plan_version_id=spv.id,
                version_number=spv.version_number,
                plan_status=sp.plan_status,
                approval_status=spv.approval_status,
                affordability_status=spv.affordability_status,
                completeness_status=spv.completeness_status,
                estimated_total_minor=spv.estimated_total_minor,
                protected_reserve_minor=spv.protected_reserve_minor,
                shortfall_minor=spv.shortfall_minor,
                needs_review=spv.needs_review,
                created_at=sp.created_at,
            )
        )
    return out


def _load_authorized_plan(
    db: Session,
    plan_id: str,
    household_id: str,
) -> tuple[ShoppingPlan, ShoppingPlanVersion, RescuePlanResponse]:
    sp = db.scalar(
        select(ShoppingPlan).where(
            ShoppingPlan.id == plan_id,
            ShoppingPlan.household_id == household_id,
        )
    )
    if not sp or not sp.active_version_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shopping plan not found.")
    spv = db.get(ShoppingPlanVersion, sp.active_version_id)
    if not spv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan version not found.")
    res = RescuePlanResponse.model_validate_json(spv.result_snapshot_json)
    res.plan_status = sp.plan_status
    res.approval_status = spv.approval_status
    res.needs_review = spv.needs_review
    return sp, spv, res


@router.get("/{plan_id}", response_model=RescuePlanResponse)
def get_plan(
    plan_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> RescuePlanResponse:
    _, _, res = _load_authorized_plan(db, plan_id, household.id)
    return res


@router.get("/{plan_id}/scenarios", response_model=list[AlternativeScenario])
def get_plan_scenarios(
    plan_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[AlternativeScenario]:
    _, _, res = _load_authorized_plan(db, plan_id, household.id)
    return res.scenarios


@router.post("/{plan_id}/confirm", response_model=RescuePlanResponse)
def confirm_plan(
    plan_id: str,
    payload: PlanConfirmIn | None = None,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> RescuePlanResponse:
    try:
        return save_confirmed_plan(
            db,
            household_id=household.id,
            plan_id=plan_id,
            expected_version_id=payload.expected_version_id if payload else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/{plan_id}/cancel", response_model=RescuePlanResponse)
def cancel_plan(
    plan_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> RescuePlanResponse:
    sp, spv, res = _load_authorized_plan(db, plan_id, household.id)
    sp.plan_status = "cancelled"
    sp.updated_at = utcnow()
    if spv.approval_status == "proposed":
        spv.approval_status = "rejected"
    db.commit()
    res.plan_status = "cancelled"
    res.approval_status = spv.approval_status
    return res


@router.post("/{plan_id}/shopping-list", response_model=ShoppingListOut)
def plan_shopping_list(
    plan_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> ShoppingListOut:
    _, _, res = _load_authorized_plan(db, plan_id, household.id)
    return generate_plan_shopping_list(res)
