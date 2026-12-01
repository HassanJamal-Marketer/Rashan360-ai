"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.adaptive import router as adaptive_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.assistant import router as assistant_router
from app.api.v1.catalog import router as catalog_router
from app.api.v1.compare import router as compare_router
from app.api.v1.haqcheck import router as haqcheck_router
from app.api.v1.household import router as household_router
from app.api.v1.planner import router as planner_router
from app.api.v1.prices import router as prices_router
from app.api.v1.quotations import router as quotations_router
from app.api.v1.retailers import router as retailers_router
from app.api.v1.system import router as system_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(system_router)
api_v1_router.include_router(adaptive_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(assistant_router)
api_v1_router.include_router(catalog_router)
api_v1_router.include_router(compare_router)
api_v1_router.include_router(haqcheck_router)
api_v1_router.include_router(planner_router)
api_v1_router.include_router(prices_router)
api_v1_router.include_router(retailers_router)
api_v1_router.include_router(quotations_router)
api_v1_router.include_router(household_router)
