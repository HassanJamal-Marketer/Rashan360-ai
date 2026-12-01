"""Deterministic Cross-City Comparable Price Comparison (Section 11).

Rules:
- Compares ONLY observations sharing the same canonical_product_id, normalized_unit,
  observation_date, and price_kind.
- Computes exact difference from the selected reference city.
- Never claims one city is cheapest overall based on a single commodity.
- Never recommends intercity travel or presents PBS prices as executable store offers.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import CanonicalProduct, City
from app.models.pricing import PriceObservation, SourceDocument
from app.services.analytics.market_trends import compute_price_change


def _q2(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def compare_city_prices(
    db: Session,
    *,
    product_id: str,
    reference_city_id: str = "lahore",
    price_kind: str = "PBS_AVERAGE",
    observation_date: date | None = None,
    city_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Compare observed prices for a single commodity across verified cities on the same date."""
    prod = db.get(CanonicalProduct, product_id)
    ref_city = db.get(City, reference_city_id)

    avail_dates = [
        r[0]
        for r in db.execute(
            select(PriceObservation.observation_date)
            .where(
                PriceObservation.is_demo.is_(False),
                PriceObservation.canonical_product_id == product_id,
                PriceObservation.price_kind == price_kind,
            )
            .distinct()
            .order_by(PriceObservation.observation_date.desc())
        ).all()
    ]

    if not avail_dates:
        return {
            "product_id": product_id,
            "product_name": prod.canonical_name if prod else product_id,
            "price_kind": price_kind,
            "observation_date": None,
            "reference_city_id": reference_city_id,
            "reference_price_pkr": None,
            "cities": [],
            "note": "No authentic comparable observations available for this commodity and price kind.",
        }

    eff_date = observation_date if observation_date in avail_dates else avail_dates[0]
    date_fallback_used = observation_date is not None and observation_date != eff_date

    stmt = (
        select(PriceObservation, City, SourceDocument)
        .join(City, PriceObservation.city_id == City.id)
        .outerjoin(SourceDocument, PriceObservation.source_document_id == SourceDocument.id)
        .where(
            PriceObservation.is_demo.is_(False),
            PriceObservation.canonical_product_id == product_id,
            PriceObservation.price_kind == price_kind,
            PriceObservation.observation_date == eff_date,
        )
        .order_by(PriceObservation.created_at.desc())
    )
    if city_ids:
        stmt = stmt.where(PriceObservation.city_id.in_(city_ids))

    rows = db.execute(stmt).all()

    seen_cities: dict[str, tuple[PriceObservation, City, SourceDocument | None]] = {}
    unit_seen: str | None = None
    for obs, city, doc in rows:
        if city.id in seen_cities:
            continue
        if unit_seen is None:
            unit_seen = obs.normalized_unit
        if obs.normalized_unit != unit_seen:
            continue
        seen_cities[city.id] = (obs, city, doc)

    ref_price: Decimal | None = None
    if reference_city_id in seen_cities:
        ref_price = Decimal(str(seen_cities[reference_city_id][0].normalized_unit_price))

    city_entries: list[dict[str, Any]] = []
    for cid, (obs, city, doc) in seen_cities.items():
        up = Decimal(str(obs.normalized_unit_price))
        diff_info = compute_price_change(ref_price, up) if ref_price is not None else None
        city_entries.append(
            {
                "city_id": cid,
                "city_name": city.canonical_name,
                "province": city.province,
                "observed_price_pkr": _q2(up),
                "normalized_unit": obs.normalized_unit,
                "observation_date": obs.observation_date.isoformat(),
                "source_reference": obs.source_reference or (doc.document_title if doc else None),
                "is_reference_city": cid == reference_city_id,
                "difference_from_reference_pkr": (
                    diff_info["absolute_change_pkr"] if diff_info and diff_info["available"] else None
                ),
                "difference_from_reference_pct": (
                    diff_info["percentage_change_display"] if diff_info and diff_info["available"] else None
                ),
                "_sort_price": up,
            }
        )

    city_entries.sort(key=lambda x: (x["_sort_price"], x["city_name"]))
    for c in city_entries:
        c.pop("_sort_price", None)

    return {
        "product_id": product_id,
        "product_name": prod.canonical_name if prod else product_id,
        "specification": prod.specification if prod else None,
        "price_kind": price_kind,
        "normalized_unit": unit_seen or (prod.base_unit if prod else "kg"),
        "observation_date": eff_date.isoformat(),
        "date_fallback_disclosed": date_fallback_used,
        "available_dates": [d.isoformat() for d in avail_dates],
        "reference_city_id": reference_city_id,
        "reference_city_name": ref_city.canonical_name if ref_city else reference_city_id,
        "reference_price_pkr": _q2(ref_price) if ref_price is not None else None,
        "city_count": len(city_entries),
        "cities": city_entries,
        "note": (
            "Cross-city comparison reflects observed PBS statistical survey prices for this single "
            "commodity on the same observation date. It does not determine the cheapest city for "
            "all groceries and is not a guaranteed retail purchase price."
        ),
    }
