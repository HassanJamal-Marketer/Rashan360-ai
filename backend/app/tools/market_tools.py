"""Group 2: Market Intelligence ADK tools (READ_ONLY).

Strictly separates authentic PBS Weekly SPI statistical benchmarks from legally
enforceable district notified-price rules.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Callable

from sqlalchemy import func, select

from app.ingestion.notified.applicability import NotifiedPriceApplicabilityService
from app.models.catalog import CanonicalProduct, City
from app.models.pricing import DataSource, PriceObservation, SourceDocument
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.unit_converter import UnitConverter
from app.tools.context import ToolExecutionContext
from app.utils.finance import minor_to_pkr_str

_converter = UnitConverter()
_normalizer = ProductNormalizer(_converter)
_matcher = ProductMatcher(_normalizer)
_notified_app = NotifiedPriceApplicabilityService()


def build_market_tools(ctx: ToolExecutionContext) -> list[Callable[..., dict[str, Any]]]:
    """Create read-only market intelligence tools backed by authentic DB observations."""

    def _resolve_city_id(city_query: str) -> str | None:
        q = city_query.strip().lower()
        city = ctx.db.get(City, q)
        if city:
            return city.id
        row = ctx.db.scalar(
            select(City).where(func.lower(City.canonical_name) == q)
        )
        return row.id if row else None

    def _resolve_product_id(product_query: str) -> str | None:
        q = product_query.strip().lower()
        cp = ctx.db.get(CanonicalProduct, q)
        if cp:
            return cp.id
        res = _matcher.match(ctx.db, product_query)
        return res.candidate_product_ids[0] if res.candidate_product_ids else None

    def get_supported_cities() -> dict[str, Any]:
        """List Pakistani cities supported by Rashan360 PBS price coverage."""

        def _run() -> dict[str, Any]:
            rows = ctx.db.scalars(select(City).order_by(City.canonical_name.asc())).all()
            return {
                "count": len(rows),
                "cities": [
                    {"city_id": c.id, "name": c.canonical_name, "province": c.province}
                    for c in rows
                ],
            }

        return ctx.execute_tracked(
            "get_supported_cities",
            _run,
            summary_builder=lambda r: f"Retrieved {r.get('count', 0)} supported Pakistani cities.",
        )

    def get_pbs_prices(
        city: str,
        product: str,
        observation_date: str = "",
    ) -> dict[str, Any]:
        """Fetch authentic PBS Weekly SPI statistical market prices (minimum, average, maximum) for a city and staple commodity.

        Args:
            city: City name or ID (e.g., 'lahore', 'karachi', 'islamabad').
            product: Staple product name or canonical ID (e.g., 'sugar', 'white_sugar', 'wheat_flour', 'eggs').
            observation_date: Optional ISO date YYYY-MM-DD; selects latest observation on or before this date.
        """

        def _run() -> dict[str, Any]:
            city_id = _resolve_city_id(city)
            prod_id = _resolve_product_id(product)
            if not city_id:
                return {"found": False, "reason": f"City '{city}' is not in the supported PBS city list."}
            if not prod_id:
                return {"found": False, "reason": f"Product '{product}' did not match a canonical PBS commodity."}

            cp = ctx.db.get(CanonicalProduct, prod_id)
            city_obj = ctx.db.get(City, city_id)
            cutoff: date | None = None
            if observation_date and observation_date.strip():
                try:
                    cutoff = date.fromisoformat(observation_date.strip())
                except ValueError:
                    return {"found": False, "reason": f"Invalid ISO date '{observation_date}'."}

            date_stmt = select(PriceObservation.observation_date).where(
                PriceObservation.canonical_product_id == prod_id,
                PriceObservation.city_id == city_id,
                PriceObservation.price_kind.in_(("PBS_MINIMUM", "PBS_AVERAGE", "PBS_MAXIMUM")),
                PriceObservation.is_demo.is_(False),
            )
            if cutoff is not None:
                date_stmt = date_stmt.where(PriceObservation.observation_date <= cutoff)
            latest_date = ctx.db.scalar(
                date_stmt.order_by(PriceObservation.observation_date.desc()).limit(1)
            )
            if latest_date is None:
                return {
                    "found": False,
                    "city_id": city_id,
                    "canonical_product_id": prod_id,
                    "reason": "No authentic PBS observation found for this city, product, and date.",
                }

            rows = ctx.db.scalars(
                select(PriceObservation).where(
                    PriceObservation.canonical_product_id == prod_id,
                    PriceObservation.city_id == city_id,
                    PriceObservation.observation_date == latest_date,
                    PriceObservation.price_kind.in_(("PBS_MINIMUM", "PBS_AVERAGE", "PBS_MAXIMUM")),
                    PriceObservation.is_demo.is_(False),
                )
            ).all()

            prices: dict[str, Any] = {}
            obs_ids: list[str] = []
            doc_title = "Pakistan Bureau of Statistics (PBS) Weekly SPI"
            source_url: str | None = None
            unit = "kg"
            for r in rows:
                obs_ids.append(r.id)
                unit = r.normalized_unit
                prices[r.price_kind] = f"{Decimal(r.normalized_unit_price):.2f}"
                if r.source_document_id:
                    doc = ctx.db.get(SourceDocument, r.source_document_id)
                    if doc:
                        doc_title = doc.document_title
                        source_url = doc.document_url

            return {
                "found": True,
                "source_type": "PBS_STATISTICAL_BENCHMARK",
                "legal_status": "STATISTICAL_ONLY_NOT_LEGAL_MAXIMUM",
                "city_id": city_id,
                "city_name": city_obj.canonical_name if city_obj else city_id,
                "canonical_product_id": prod_id,
                "product_name": cp.canonical_name if cp else prod_id,
                "observation_date": latest_date.isoformat(),
                "normalized_unit": unit,
                "pbs_minimum_pkr": prices.get("PBS_MINIMUM"),
                "pbs_average_pkr": prices.get("PBS_AVERAGE"),
                "pbs_maximum_pkr": prices.get("PBS_MAXIMUM"),
                "source_document": doc_title,
                "source_url": source_url,
                "observation_ids": obs_ids,
                "disclaimer": (
                    "PBS Weekly SPI observations are historical statistical market surveys, "
                    "NOT legally enforceable maximum prices and NOT live supermarket prices."
                ),
            }

        def _refs(res: dict[str, Any]) -> list[dict[str, Any]]:
            if not res.get("found"):
                return []
            return [
                {
                    "source_type": "PBS_WEEKLY_SPI",
                    "source_title": res.get("source_document"),
                    "source_url": res.get("source_url"),
                    "observation_date": res.get("observation_date"),
                    "city": res.get("city_name"),
                    "product": res.get("product_name"),
                    "observation_ids": res.get("observation_ids", []),
                    "verification_status": "verified_official_statistic",
                }
            ]

        return ctx.execute_tracked(
            "get_pbs_prices",
            _run,
            summary_builder=lambda r: (
                f"Retrieved authentic PBS {r.get('product_name')} prices in {r.get('city_name')} "
                f"({r.get('observation_date')}): min {r.get('pbs_minimum_pkr')}, avg {r.get('pbs_average_pkr')}, max {r.get('pbs_maximum_pkr')} PKR/{r.get('normalized_unit')}."
                if r.get("found")
                else f"PBS price lookup: {r.get('reason')}"
            ),
            refs_builder=_refs,
        )

    def get_pbs_price_history(city: str, product: str) -> dict[str, Any]:
        """Fetch historical authentic PBS Weekly SPI average prices across published dates for a city and product."""

        def _run() -> dict[str, Any]:
            city_id = _resolve_city_id(city)
            prod_id = _resolve_product_id(product)
            if not city_id or not prod_id:
                return {"found": False, "points": [], "reason": "Unsupported city or product."}
            rows = ctx.db.scalars(
                select(PriceObservation)
                .where(
                    PriceObservation.canonical_product_id == prod_id,
                    PriceObservation.city_id == city_id,
                    PriceObservation.price_kind == "PBS_AVERAGE",
                    PriceObservation.is_demo.is_(False),
                )
                .order_by(PriceObservation.observation_date.asc())
            ).all()
            return {
                "found": len(rows) > 0,
                "city_id": city_id,
                "canonical_product_id": prod_id,
                "source_type": "PBS_STATISTICAL_BENCHMARK",
                "points": [
                    {
                        "observation_date": r.observation_date.isoformat(),
                        "pbs_average_pkr": f"{Decimal(r.normalized_unit_price):.2f}",
                        "normalized_unit": r.normalized_unit,
                        "observation_id": r.id,
                    }
                    for r in rows
                ],
            }

        return ctx.execute_tracked(
            "get_pbs_price_history",
            _run,
            summary_builder=lambda r: f"Retrieved {len(r.get('points', []))} historical PBS observation point(s).",
        )

    def get_applicable_notified_prices(
        district: str,
        product: str,
        transaction_date: str = "",
    ) -> dict[str, Any]:
        """Check whether an active, verified official district notified maximum price exists for a product and date."""

        def _run() -> dict[str, Any]:
            prod_id = _resolve_product_id(product)
            tx_date = date.fromisoformat(transaction_date) if transaction_date.strip() else date.today()
            res = _notified_app.lookup(
                ctx.db,
                canonical_product_id=prod_id,
                district=district,
                transaction_date=tx_date,
            )
            return {
                "outcome": res.outcome,
                "applicable_rule_found": res.applicable_rule_found,
                "maximum_price_pkr": (
                    minor_to_pkr_str(res.maximum_price_minor)
                    if res.maximum_price_minor is not None
                    else None
                ),
                "source_reference": res.source_reference,
                "effective_start": res.effective_start.isoformat() if res.effective_start else None,
                "effective_end": res.effective_end.isoformat() if res.effective_end else None,
                "verification_status": res.verification_status,
                "notes": res.applicability_evidence,
                "coverage_note": (
                    "Automated Punjab DOI acquisition is currently blocked; only verified manually imported "
                    "notifications are evaluated. PBS averages are never treated as legal maximums."
                ),
            }

        return ctx.execute_tracked(
            "get_applicable_notified_prices",
            _run,
            summary_builder=lambda r: f"Checked verified notified-price rules: outcome={r.get('outcome')}.",
        )

    def get_price_source_status() -> dict[str, Any]:
        """Summarize authentic price data sources and observation counts currently in Rashan360."""

        def _run() -> dict[str, Any]:
            counts = dict(
                ctx.db.execute(
                    select(PriceObservation.price_kind, func.count())
                    .where(PriceObservation.is_demo.is_(False))
                    .group_by(PriceObservation.price_kind)
                ).all()
            )
            sources = ctx.db.scalars(select(DataSource)).all()
            return {
                "observation_counts_by_kind": {k: int(v) for k, v in counts.items()},
                "data_sources": [
                    {
                        "source_name": s.source_name,
                        "source_type": s.source_type,
                        "verification_status": s.verification_status,
                        "access_method": s.access_method,
                    }
                    for s in sources
                ],
            }

        return ctx.execute_tracked(
            "get_price_source_status",
            _run,
            summary_builder=lambda r: "Retrieved authentic price data source coverage status.",
        )

    return [
        get_supported_cities,
        get_pbs_prices,
        get_pbs_price_history,
        get_applicable_notified_prices,
        get_price_source_status,
    ]
