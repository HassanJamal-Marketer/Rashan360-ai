"""Deterministic Historical Market Trends & Market Movers (Sections 7–10).

Rules:
- Strictly separates price kinds (PBS_MINIMUM, PBS_AVERAGE, PBS_MAXIMUM, RETAILER_ADVERTISED, etc.).
- Compares ONLY compatible observations (same product, specification, normalized_unit, city, price_kind).
- Uses exact Decimal arithmetic; returns None/unavailable on zero or missing baseline (never NaN/Infinity).
- Never interpolates missing dates or invents historical prices.
- Distinguishes observation_date, publication_date, and retrieved_at.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import CanonicalProduct, City
from app.models.pricing import PriceObservation, SourceDocument
from app.utils.finance import minor_to_pkr_str


def _quant2(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def compute_price_change(
    previous_unit_price: Decimal | None,
    current_unit_price: Decimal | None,
) -> dict[str, Any]:
    """Exact Decimal absolute and percentage price change with zero/missing guards."""
    if previous_unit_price is None or current_unit_price is None or previous_unit_price <= 0:
        return {
            "available": False,
            "absolute_change_pkr": None,
            "percentage_change": None,
            "percentage_change_display": None,
            "direction": "unavailable",
        }
    diff = current_unit_price - previous_unit_price
    pct = (diff / previous_unit_price) * Decimal("100")
    direction = "increased" if diff > 0 else ("decreased" if diff < 0 else "unchanged")
    return {
        "available": True,
        "absolute_change_pkr": _quant2(diff),
        "percentage_change": str(pct.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
        "percentage_change_display": _quant2(pct),
        "direction": direction,
    }


def get_market_price_trends(
    db: Session,
    *,
    city_id: str,
    product_id: str,
    price_kind: str = "PBS_AVERAGE",
    start_date: date | None = None,
    end_date: date | None = None,
    include_all_pbs_bands: bool = True,
) -> dict[str, Any]:
    """Return authentic historical price series (min/avg/max where available) without interpolation."""
    city = db.get(City, city_id)
    prod = db.get(CanonicalProduct, product_id)

    kinds = (
        ["PBS_MINIMUM", "PBS_AVERAGE", "PBS_MAXIMUM"]
        if include_all_pbs_bands and price_kind.startswith("PBS_")
        else [price_kind]
    )

    stmt = (
        select(PriceObservation, SourceDocument)
        .outerjoin(SourceDocument, PriceObservation.source_document_id == SourceDocument.id)
        .where(
            PriceObservation.is_demo.is_(False),
            PriceObservation.city_id == city_id,
            PriceObservation.canonical_product_id == product_id,
            PriceObservation.price_kind.in_(kinds),
        )
        .order_by(PriceObservation.observation_date.asc(), PriceObservation.created_at.desc())
    )
    if start_date is not None:
        stmt = stmt.where(PriceObservation.observation_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(PriceObservation.observation_date <= end_date)

    rows = db.execute(stmt).all()

    # Group by observation_date; keep latest ingested row per (date, price_kind)
    by_date: dict[date, dict[str, Any]] = {}
    unit_seen: str | None = None
    for obs, doc in rows:
        d = obs.observation_date
        if unit_seen is None:
            unit_seen = obs.normalized_unit
        if obs.normalized_unit != unit_seen:
            # Never mix incompatible normalized units in one series
            continue
        entry = by_date.setdefault(
            d,
            {
                "observation_date": d.isoformat(),
                "publication_date": doc.publication_date.isoformat() if doc and doc.publication_date else None,
                "retrieved_at": obs.retrieved_at.isoformat() if obs.retrieved_at else None,
                "normalized_unit": obs.normalized_unit,
                "pbs_minimum_pkr": None,
                "pbs_average_pkr": None,
                "pbs_maximum_pkr": None,
                "selected_price_pkr": None,
                "source_reference": obs.source_reference or (doc.document_title if doc else None),
            },
        )
        up = Decimal(str(obs.normalized_unit_price))
        p_str = _quant2(up)
        if obs.price_kind == "PBS_MINIMUM" and entry["pbs_minimum_pkr"] is None:
            entry["pbs_minimum_pkr"] = p_str
        elif obs.price_kind == "PBS_AVERAGE" and entry["pbs_average_pkr"] is None:
            entry["pbs_average_pkr"] = p_str
        elif obs.price_kind == "PBS_MAXIMUM" and entry["pbs_maximum_pkr"] is None:
            entry["pbs_maximum_pkr"] = p_str
        if obs.price_kind == price_kind and entry["selected_price_pkr"] is None:
            entry["selected_price_pkr"] = p_str

    sorted_dates = sorted(by_date.keys())
    series = [by_date[d] for d in sorted_dates]

    # Compute period-over-period change for the primary requested price_kind
    valid_points = [
        (p["observation_date"], Decimal(p["selected_price_pkr"]))
        for p in series
        if p["selected_price_pkr"] is not None
    ]
    if len(valid_points) >= 2:
        first_date, first_val = valid_points[0]
        last_date, last_val = valid_points[-1]
        prev_date, prev_val = valid_points[-2]
        period_change = compute_price_change(first_val, last_val)
        latest_step_change = compute_price_change(prev_val, last_val)
    elif len(valid_points) == 1:
        first_date, first_val = valid_points[0]
        last_date, last_val = valid_points[0]
        prev_date = None
        period_change = compute_price_change(None, None)
        latest_step_change = compute_price_change(None, None)
    else:
        first_date = last_date = prev_date = None
        period_change = compute_price_change(None, None)
        latest_step_change = compute_price_change(None, None)

    return {
        "city_id": city_id,
        "city_name": city.canonical_name if city else city_id,
        "product_id": product_id,
        "product_name": prod.canonical_name if prod else product_id,
        "specification": prod.specification if prod else None,
        "price_kind": price_kind,
        "normalized_unit": unit_seen or (prod.base_unit if prod else "kg"),
        "observation_count": len(series),
        "available_dates": [p["observation_date"] for p in series],
        "series": series,
        "period_change": {
            "from_date": first_date,
            "to_date": last_date,
            **period_change,
        },
        "latest_change": {
            "from_date": prev_date,
            "to_date": last_date,
            **latest_step_change,
        },
        "methodology_note": (
            "Observations are exact stored values for identical product, city, normalized unit, "
            "and price kind. Missing dates are never interpolated. PBS observations are statistical "
            "market surveys, not executable retailer offers or legal maximum prices."
        ),
    }


def get_market_movers(
    db: Session,
    *,
    city_id: str,
    price_kind: str = "PBS_AVERAGE",
    baseline_date: date | None = None,
    current_date: date | None = None,
    limit: int = 8,
) -> dict[str, Any]:
    """Rank largest comparable price increases, decreases, and unchanged commodities."""
    city = db.get(City, city_id)
    avail_dates = [
        r[0]
        for r in db.execute(
            select(PriceObservation.observation_date)
            .where(
                PriceObservation.is_demo.is_(False),
                PriceObservation.city_id == city_id,
                PriceObservation.price_kind == price_kind,
            )
            .distinct()
            .order_by(PriceObservation.observation_date.asc())
        ).all()
    ]

    if len(avail_dates) < 2:
        return {
            "city_id": city_id,
            "city_name": city.canonical_name if city else city_id,
            "price_kind": price_kind,
            "available_dates": [d.isoformat() for d in avail_dates],
            "baseline_date": avail_dates[0].isoformat() if avail_dates else None,
            "current_date": avail_dates[-1].isoformat() if avail_dates else None,
            "increases": [],
            "decreases": [],
            "unchanged": [],
            "comparable_count": 0,
            "note": "At least two comparable observation dates are required to rank market movers.",
        }

    eff_curr = current_date if current_date in avail_dates else avail_dates[-1]
    prior_candidates = [d for d in avail_dates if d < eff_curr]
    eff_base = (
        baseline_date
        if (baseline_date in avail_dates and baseline_date < eff_curr)
        else (prior_candidates[-1] if prior_candidates else avail_dates[0])
    )

    rows = db.execute(
        select(PriceObservation, CanonicalProduct, SourceDocument)
        .join(CanonicalProduct, PriceObservation.canonical_product_id == CanonicalProduct.id)
        .outerjoin(SourceDocument, PriceObservation.source_document_id == SourceDocument.id)
        .where(
            PriceObservation.is_demo.is_(False),
            PriceObservation.city_id == city_id,
            PriceObservation.price_kind == price_kind,
            PriceObservation.observation_date.in_([eff_base, eff_curr]),
        )
        .order_by(PriceObservation.created_at.desc())
    ).all()

    by_prod: dict[str, dict[date, tuple[PriceObservation, CanonicalProduct, SourceDocument | None]]] = defaultdict(dict)
    for obs, prod, doc in rows:
        if obs.observation_date not in by_prod[prod.id]:
            by_prod[prod.id][obs.observation_date] = (obs, prod, doc)

    movers: list[dict[str, Any]] = []
    for pid, dmap in by_prod.items():
        if eff_base not in dmap or eff_curr not in dmap:
            continue
        obs_b, prod, doc_b = dmap[eff_base]
        obs_c, _, doc_c = dmap[eff_curr]
        # Strict comparability: same normalized unit and positive baseline
        if obs_b.normalized_unit != obs_c.normalized_unit:
            continue
        p_b = Decimal(str(obs_b.normalized_unit_price))
        p_c = Decimal(str(obs_c.normalized_unit_price))
        chg = compute_price_change(p_b, p_c)
        if not chg["available"]:
            continue
        movers.append(
            {
                "product_id": pid,
                "product_name": prod.canonical_name,
                "specification": prod.specification,
                "city_id": city_id,
                "city_name": city.canonical_name if city else city_id,
                "normalized_unit": obs_c.normalized_unit,
                "price_kind": price_kind,
                "baseline_date": eff_base.isoformat(),
                "current_date": eff_curr.isoformat(),
                "previous_price_pkr": _quant2(p_b),
                "current_price_pkr": _quant2(p_c),
                "absolute_change_pkr": chg["absolute_change_pkr"],
                "percentage_change": chg["percentage_change"],
                "percentage_change_display": chg["percentage_change_display"],
                "direction": chg["direction"],
                "source_reference": obs_c.source_reference or (doc_c.document_title if doc_c else None),
                "baseline_source_reference": obs_b.source_reference or (doc_b.document_title if doc_b else None),
                "_pct_sort": Decimal(chg["percentage_change"]),
            }
        )

    increases = sorted(
        [m for m in movers if m["direction"] == "increased"],
        key=lambda x: x["_pct_sort"],
        reverse=True,
    )[:limit]
    decreases = sorted(
        [m for m in movers if m["direction"] == "decreased"],
        key=lambda x: x["_pct_sort"],
    )[:limit]
    unchanged = [m for m in movers if m["direction"] == "unchanged"][:limit]

    for lst in (increases, decreases, unchanged):
        for item in lst:
            item.pop("_pct_sort", None)

    return {
        "city_id": city_id,
        "city_name": city.canonical_name if city else city_id,
        "price_kind": price_kind,
        "available_dates": [d.isoformat() for d in avail_dates],
        "baseline_date": eff_base.isoformat(),
        "current_date": eff_curr.isoformat(),
        "comparable_count": len(movers),
        "increases": increases,
        "decreases": decreases,
        "unchanged": unchanged,
        "note": (
            f"City-level comparable {price_kind} changes for {city.canonical_name if city else city_id} "
            f"between {eff_base.isoformat()} and {eff_curr.isoformat()}. Not national CPI."
        ),
    }
