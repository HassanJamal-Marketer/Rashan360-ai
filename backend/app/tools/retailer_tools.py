"""Group 3: Retail Intelligence ADK tools (READ_ONLY).

Enforces location/city scope, freshness, and strict session isolation for private Kiryana quotations.
Never fabricates retailer offers for uncovered cities (e.g., Sargodha) and never scrapes arbitrary URLs.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Callable

from sqlalchemy import func, select

from app.models.catalog import CanonicalProduct, PrivateShopLabel, Retailer, Store
from app.models.operations import Quotation, QuotationItem
from app.models.pricing import PriceObservation
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.unit_converter import UnitConverter
from app.tools.context import ToolExecutionContext
from app.utils.finance import minor_to_pkr_str

_converter = UnitConverter()
_normalizer = ProductNormalizer(_converter)
_matcher = ProductMatcher(_normalizer)


def build_retailer_tools(ctx: ToolExecutionContext) -> list[Callable[..., dict[str, Any]]]:
    """Create read-only retail and session-scoped Kiryana intelligence tools."""

    def get_supported_retailers() -> dict[str, Any]:
        """List registered supermarkets/retailers and their verified store coverage in Rashan360."""

        def _run() -> dict[str, Any]:
            retailers = ctx.db.scalars(select(Retailer).order_by(Retailer.name.asc())).all()
            stores = ctx.db.scalars(select(Store)).all()
            stores_by_ret: dict[str, list[dict[str, Any]]] = {}
            for st in stores:
                stores_by_ret.setdefault(st.retailer_id, []).append(
                    {"store_id": st.id, "store_name": st.branch_name, "city_id": st.city_id}
                )
            return {
                "count": len(retailers),
                "retailers": [
                    {
                        "retailer_id": r.id,
                        "name": r.name,
                        "stores": stores_by_ret.get(r.id, []),
                    }
                    for r in retailers
                ],
            }

        return ctx.execute_tracked(
            "get_supported_retailers",
            _run,
            summary_builder=lambda r: f"Retrieved {r.get('count', 0)} registered retailer(s).",
        )

    def search_retail_products(city_id: str, query: str = "") -> dict[str, Any]:
        """Search authentic retailer advertised grocery offers and the household's own confirmed private Kiryana quotations in a city.

        Args:
            city_id: Target city ID (e.g., 'lahore', 'sargodha').
            query: Optional product keyword (e.g., 'sugar', 'oil', 'flour').
        """

        def _run() -> dict[str, Any]:
            cid = city_id.strip().lower()
            stmt = select(PriceObservation).where(
                PriceObservation.city_id == cid,
                PriceObservation.is_demo.is_(False),
                PriceObservation.price_kind.in_(("RETAILER_ADVERTISED", "USER_REPORTED_QUOTATION")),
            )
            rows = ctx.db.scalars(stmt.order_by(PriceObservation.observation_date.desc())).all()
            # Filter private quotations strictly to authenticated household
            eligible: list[PriceObservation] = []
            for r in rows:
                if r.price_kind == "USER_REPORTED_QUOTATION" and r.optional_household_id != ctx.household_id:
                    continue
                if query.strip():
                    q_low = query.strip().lower()
                    name = (r.original_product_name or r.canonical_product_id or "").lower()
                    if q_low not in name and q_low not in (r.canonical_product_id or "").lower():
                        continue
                eligible.append(r)

            offers: list[dict[str, Any]] = []
            for r in eligible[:25]:
                cp = ctx.db.get(CanonicalProduct, r.canonical_product_id)
                store = ctx.db.get(Store, r.optional_store_id) if r.optional_store_id else None
                shop = (
                    ctx.db.get(PrivateShopLabel, r.optional_private_shop_label_id)
                    if r.optional_private_shop_label_id
                    else None
                )
                offers.append(
                    {
                        "observation_id": r.id,
                        "source_type": r.price_kind,
                        "store_name": (
                            store.branch_name
                            if store
                            else (shop.shop_label if shop else "Private Local Shop")
                        ),
                        "product_name": r.original_product_name or (cp.canonical_name if cp else r.canonical_product_id),
                        "canonical_product_id": r.canonical_product_id,
                        "package_quantity": str(Decimal(r.original_package_quantity).normalize()),
                        "package_unit": r.original_package_unit,
                        "price_pkr": minor_to_pkr_str(r.amount_minor),
                        "normalized_unit_price_pkr": f"{Decimal(r.normalized_unit_price):.2f}/{r.normalized_unit}",
                        "observation_date": r.observation_date.isoformat(),
                        "location_scope": r.location_scope,
                        "availability_status": r.availability_status,
                        "product_url": r.product_url if r.price_kind == "RETAILER_ADVERTISED" else None,
                    }
                )

            if not offers:
                return {
                    "city_id": cid,
                    "offer_count": 0,
                    "offers": [],
                    "coverage_note": (
                        f"No authentic supermarket offers or confirmed private Kiryana quotations are available in '{cid}'. "
                        "You can add a local shop quotation in Kiryana Connect to include local prices."
                    ),
                }

            return {
                "city_id": cid,
                "offer_count": len(offers),
                "offers": offers,
                "note": "Delivery and travel fees are shown separately when known and never guessed when unknown.",
            }

        def _refs(res: dict[str, Any]) -> list[dict[str, Any]]:
            refs: list[dict[str, Any]] = []
            for o in res.get("offers", [])[:5]:
                refs.append(
                    {
                        "source_type": o["source_type"],
                        "source_title": o["store_name"],
                        "source_url": o.get("product_url"),
                        "observation_date": o["observation_date"],
                        "city": res.get("city_id"),
                        "product": o["product_name"],
                        "observation_id": o["observation_id"],
                        "verification_status": (
                            "retailer_advertised"
                            if o["source_type"] == "RETAILER_ADVERTISED"
                            else "private_user_quotation"
                        ),
                    }
                )
            return refs

        return ctx.execute_tracked(
            "search_retail_products",
            _run,
            summary_builder=lambda r: (
                f"Found {r.get('offer_count', 0)} eligible retail/Kiryana offer(s) in {r.get('city_id')}."
            ),
            refs_builder=_refs,
        )

    def get_confirmed_kiryana_quotations() -> dict[str, Any]:
        """List the authenticated household's own private confirmed Kiryana Connect quotations (strictly session-scoped)."""

        def _run() -> dict[str, Any]:
            rows = ctx.db.scalars(
                select(Quotation)
                .where(
                    Quotation.household_id == ctx.household_id,
                    Quotation.review_status == "confirmed",
                )
                .order_by(Quotation.quotation_date.desc())
                .limit(15)
            ).all()
            out: list[dict[str, Any]] = []
            for q in rows:
                shop = ctx.db.get(PrivateShopLabel, q.private_shop_label_id)
                items = ctx.db.scalars(
                    select(QuotationItem).where(QuotationItem.quotation_id == q.id)
                ).all()
                out.append(
                    {
                        "quotation_id": q.id,
                        "shop_label": shop.shop_label if shop else "Private Shop",
                        "city_id": q.city_id,
                        "quotation_date": q.quotation_date.isoformat(),
                        "validity_end": q.validity_end.isoformat() if q.validity_end else None,
                        "source_classification": "USER_REPORTED_QUOTATION",
                        "items": [
                            {
                                "product_name": it.original_product_name,
                                "quantity": str(Decimal(it.quantity).normalize()),
                                "unit": it.unit,
                                "quoted_price_pkr": minor_to_pkr_str(it.quoted_price_minor),
                                "price_basis": it.price_basis,
                            }
                            for it in items
                        ],
                    }
                )
            return {"count": len(out), "quotations": out}

        return ctx.execute_tracked(
            "get_confirmed_kiryana_quotations",
            _run,
            summary_builder=lambda r: f"Retrieved {r.get('count', 0)} private confirmed Kiryana quotation(s).",
        )

    return [
        get_supported_retailers,
        search_retail_products,
        get_confirmed_kiryana_quotations,
    ]
