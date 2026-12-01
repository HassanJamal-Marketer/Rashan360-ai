"""Deterministic Personal Grocery Basket Versioning, Cost Index & Inflation Contributions (Sections 12–17).

Rules:
- Each PersonalBasketVersion freezes quantities, units, city, baseline_date, and price_kind immutably.
- Modifying basket composition creates a new version_number; historical versions remain untouched.
- Full basket inflation requires 100% comparable coverage (same product, normalized_unit, city, price_kind).
- If coverage < 100%, full_basket_inflation is explicitly None/unavailable, and an optional
  clearly labeled `matched_subset` index is computed using strictly the identical matched items in both periods.
- Clearly labeled as 'Personal grocery basket inflation', NEVER 'Pakistan CPI' or official national inflation.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analytics import PersonalBasket, PersonalBasketItem, PersonalBasketVersion
from app.models.catalog import CanonicalProduct, City
from app.models.pricing import PriceObservation, SourceDocument
from app.services.analytics.purchasing_power import calculate_purchasing_power
from app.utils.finance import minor_to_pkr_str


def _q2(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _q4(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def _q6(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def _to_minor(pkr_decimal: Decimal) -> int:
    return int((pkr_decimal * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _serialize_version(db: Session, ver: PersonalBasketVersion) -> dict[str, Any]:
    items = db.scalars(
        select(PersonalBasketItem)
        .where(PersonalBasketItem.basket_version_id == ver.id)
        .order_by(PersonalBasketItem.display_order.asc())
    ).all()
    prod_ids = [it.canonical_product_id for it in items]
    prod_map = (
        {
            p.id: p.canonical_name
            for p in db.scalars(
                select(CanonicalProduct).where(CanonicalProduct.id.in_(prod_ids))
            ).all()
        }
        if prod_ids
        else {}
    )
    return {
        "id": ver.id,
        "basket_id": ver.basket_id,
        "version_number": ver.version_number,
        "baseline_date": ver.baseline_date.isoformat(),
        "city_id": ver.city_id,
        "price_source_type": ver.price_source_type,
        "price_kind": ver.price_kind,
        "change_note": ver.change_note,
        "created_at": ver.created_at.isoformat(),
        "items": [
            {
                "id": it.id,
                "canonical_product_id": it.canonical_product_id,
                "product_name": prod_map.get(it.canonical_product_id, it.canonical_product_id),
                "specification": it.specification,
                "fixed_quantity": str(Decimal(it.fixed_quantity).normalize()),
                "normalized_unit": it.normalized_unit,
                "display_order": it.display_order,
            }
            for it in items
        ],
    }


def _serialize_basket(db: Session, basket: PersonalBasket, *, include_versions: bool = False) -> dict[str, Any]:
    active_ver = db.get(PersonalBasketVersion, basket.active_version_id) if basket.active_version_id else None
    city = db.get(City, basket.city_id)
    out: dict[str, Any] = {
        "id": basket.id,
        "name": basket.name,
        "city_id": basket.city_id,
        "city_name": city.canonical_name if city else basket.city_id,
        "price_source_type": basket.price_source_type,
        "price_kind": basket.price_kind,
        "active_version_id": basket.active_version_id,
        "active_version": _serialize_version(db, active_ver) if active_ver else None,
        "created_at": basket.created_at.isoformat(),
        "updated_at": basket.updated_at.isoformat(),
    }
    if include_versions:
        vers = db.scalars(
            select(PersonalBasketVersion)
            .where(PersonalBasketVersion.basket_id == basket.id)
            .order_by(PersonalBasketVersion.version_number.desc())
        ).all()
        out["versions"] = [_serialize_version(db, v) for v in vers]
    return out


def create_personal_basket(
    db: Session,
    *,
    household_id: str,
    name: str,
    city_id: str,
    baseline_date: date,
    items: list[dict[str, Any]],
    price_source_type: str = "pbs_spi",
    price_kind: str = "PBS_AVERAGE",
    change_note: str | None = "Initial basket composition",
) -> dict[str, Any]:
    """Create a new household-scoped personal basket with immutable version 1."""
    if not items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A personal basket must include at least one commodity.",
        )
    if db.get(City, city_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"City '{city_id}' not found.")

    seen_prods: set[str] = set()
    for it in items:
        pid = str(it["canonical_product_id"])
        if pid in seen_prods:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Duplicate product '{pid}' in basket.",
            )
        seen_prods.add(pid)
        if db.get(CanonicalProduct, pid) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Product '{pid}' not found.")
        if Decimal(str(it["fixed_quantity"])) <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Quantity for '{pid}' must be positive.",
            )

    basket = PersonalBasket(
        household_id=household_id,
        name=name.strip(),
        city_id=city_id,
        price_source_type=price_source_type,
        price_kind=price_kind,
    )
    db.add(basket)
    db.flush()

    ver = PersonalBasketVersion(
        basket_id=basket.id,
        version_number=1,
        baseline_date=baseline_date,
        city_id=city_id,
        price_source_type=price_source_type,
        price_kind=price_kind,
        change_note=change_note,
    )
    db.add(ver)
    db.flush()

    for idx, it in enumerate(items):
        db.add(
            PersonalBasketItem(
                basket_version_id=ver.id,
                canonical_product_id=str(it["canonical_product_id"]),
                specification=it.get("specification"),
                fixed_quantity=Decimal(str(it["fixed_quantity"])),
                normalized_unit=str(it["normalized_unit"]),
                display_order=idx,
            )
        )

    basket.active_version_id = ver.id
    db.commit()
    db.refresh(basket)
    return _serialize_basket(db, basket, include_versions=True)


def add_personal_basket_version(
    db: Session,
    *,
    household_id: str,
    basket_id: str,
    baseline_date: date,
    items: list[dict[str, Any]],
    city_id: str | None = None,
    price_source_type: str | None = None,
    price_kind: str | None = None,
    change_note: str | None = "Updated basket composition",
) -> dict[str, Any]:
    """Create a new immutable version without mutating any historical basket version."""
    basket = db.scalar(
        select(PersonalBasket).where(
            PersonalBasket.id == basket_id,
            PersonalBasket.household_id == household_id,
        )
    )
    if basket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Personal basket not found.")
    if not items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A personal basket version must include at least one commodity.",
        )

    latest_ver = db.scalar(
        select(PersonalBasketVersion)
        .where(PersonalBasketVersion.basket_id == basket.id)
        .order_by(PersonalBasketVersion.version_number.desc())
        .limit(1)
    )
    next_num = (latest_ver.version_number + 1) if latest_ver else 1

    eff_city = city_id or basket.city_id
    eff_source = price_source_type or basket.price_source_type
    eff_kind = price_kind or basket.price_kind

    ver = PersonalBasketVersion(
        basket_id=basket.id,
        version_number=next_num,
        baseline_date=baseline_date,
        city_id=eff_city,
        price_source_type=eff_source,
        price_kind=eff_kind,
        change_note=change_note,
    )
    db.add(ver)
    db.flush()

    seen_prods: set[str] = set()
    for idx, it in enumerate(items):
        pid = str(it["canonical_product_id"])
        if pid in seen_prods:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Duplicate product '{pid}' in basket version.",
            )
        seen_prods.add(pid)
        if Decimal(str(it["fixed_quantity"])) <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Quantity for '{pid}' must be positive.",
            )
        db.add(
            PersonalBasketItem(
                basket_version_id=ver.id,
                canonical_product_id=pid,
                specification=it.get("specification"),
                fixed_quantity=Decimal(str(it["fixed_quantity"])),
                normalized_unit=str(it["normalized_unit"]),
                display_order=idx,
            )
        )

    basket.active_version_id = ver.id
    basket.city_id = eff_city
    basket.price_source_type = eff_source
    basket.price_kind = eff_kind
    db.commit()
    db.refresh(basket)
    return _serialize_basket(db, basket, include_versions=True)


def list_personal_baskets(db: Session, *, household_id: str) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(PersonalBasket)
        .where(PersonalBasket.household_id == household_id)
        .order_by(PersonalBasket.updated_at.desc())
    ).all()
    return [_serialize_basket(db, b, include_versions=False) for b in rows]


def get_personal_basket_detail(db: Session, *, household_id: str, basket_id: str) -> dict[str, Any]:
    basket = db.scalar(
        select(PersonalBasket).where(
            PersonalBasket.id == basket_id,
            PersonalBasket.household_id == household_id,
        )
    )
    if basket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Personal basket not found.")
    return _serialize_basket(db, basket, include_versions=True)


def _fetch_obs_for_date(
    db: Session,
    *,
    city_id: str,
    price_kind: str,
    product_ids: list[str],
    obs_date: date,
) -> dict[str, tuple[PriceObservation, SourceDocument | None]]:
    if not product_ids:
        return {}
    rows = db.execute(
        select(PriceObservation, SourceDocument)
        .outerjoin(SourceDocument, PriceObservation.source_document_id == SourceDocument.id)
        .where(
            PriceObservation.is_demo.is_(False),
            PriceObservation.city_id == city_id,
            PriceObservation.price_kind == price_kind,
            PriceObservation.canonical_product_id.in_(product_ids),
            PriceObservation.observation_date == obs_date,
        )
        .order_by(PriceObservation.created_at.desc())
    ).all()
    out: dict[str, tuple[PriceObservation, SourceDocument | None]] = {}
    for obs, doc in rows:
        if obs.canonical_product_id not in out:
            out[obs.canonical_product_id] = (obs, doc)
    return out


def calculate_personal_basket_index(
    db: Session,
    *,
    household_id: str,
    basket_id: str,
    version_id: str | None = None,
    current_date: date | None = None,
) -> dict[str, Any]:
    """Compute fixed-quantity personal basket cost index, contributions, coverage, and purchasing power."""
    basket = db.scalar(
        select(PersonalBasket).where(
            PersonalBasket.id == basket_id,
            PersonalBasket.household_id == household_id,
        )
    )
    if basket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Personal basket not found.")

    ver_id = version_id or basket.active_version_id
    ver = db.scalar(
        select(PersonalBasketVersion).where(
            PersonalBasketVersion.id == ver_id,
            PersonalBasketVersion.basket_id == basket.id,
        )
    )
    if ver is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Basket version not found.")

    items = db.scalars(
        select(PersonalBasketItem)
        .where(PersonalBasketItem.basket_version_id == ver.id)
        .order_by(PersonalBasketItem.display_order.asc())
    ).all()

    prod_ids = [it.canonical_product_id for it in items]
    prod_map = {
        p.id: p
        for p in db.scalars(
            select(CanonicalProduct).where(CanonicalProduct.id.in_(prod_ids))
        ).all()
    }
    city = db.get(City, ver.city_id)

    # Determine effective current observation date (never silently outside available dates)
    avail_dates = [
        r[0]
        for r in db.execute(
            select(PriceObservation.observation_date)
            .where(
                PriceObservation.is_demo.is_(False),
                PriceObservation.city_id == ver.city_id,
                PriceObservation.price_kind == ver.price_kind,
                PriceObservation.canonical_product_id.in_(prod_ids),
            )
            .distinct()
            .order_by(PriceObservation.observation_date.asc())
        ).all()
    ]
    eff_curr_date = current_date if current_date is not None else (avail_dates[-1] if avail_dates else ver.baseline_date)

    base_obs = _fetch_obs_for_date(
        db, city_id=ver.city_id, price_kind=ver.price_kind, product_ids=prod_ids, obs_date=ver.baseline_date
    )
    curr_obs = _fetch_obs_for_date(
        db, city_id=ver.city_id, price_kind=ver.price_kind, product_ids=prod_ids, obs_date=eff_curr_date
    )

    missing_baseline: list[str] = []
    missing_current: list[str] = []
    incompatible_items: list[dict[str, str]] = []
    matched_rows: list[dict[str, Any]] = []

    matched_base_total_dec = Decimal("0")
    matched_curr_total_dec = Decimal("0")

    for it in items:
        pid = it.canonical_product_id
        prod = prod_map.get(pid)
        pname = prod.canonical_name if prod else pid
        qty = Decimal(str(it.fixed_quantity))

        b_entry = base_obs.get(pid)
        c_entry = curr_obs.get(pid)

        if b_entry is None:
            missing_baseline.append(pid)
            continue
        if c_entry is None:
            missing_current.append(pid)
            continue

        obs_b, doc_b = b_entry
        obs_c, doc_c = c_entry

        if obs_b.normalized_unit != it.normalized_unit or obs_c.normalized_unit != it.normalized_unit:
            incompatible_items.append(
                {
                    "product_id": pid,
                    "reason": (
                        f"Unit mismatch: basket requires '{it.normalized_unit}', "
                        f"baseline='{obs_b.normalized_unit}', current='{obs_c.normalized_unit}'."
                    ),
                }
            )
            continue

        b_unit_price = Decimal(str(obs_b.normalized_unit_price))
        c_unit_price = Decimal(str(obs_c.normalized_unit_price))
        if b_unit_price <= 0 or c_unit_price <= 0:
            incompatible_items.append(
                {"product_id": pid, "reason": "Zero or non-positive unit price observation."}
            )
            continue

        b_cost = qty * b_unit_price
        c_cost = qty * c_unit_price
        delta_cost = c_cost - b_cost

        matched_base_total_dec += b_cost
        matched_curr_total_dec += c_cost

        matched_rows.append(
            {
                "product_id": pid,
                "product_name": pname,
                "fixed_quantity": str(qty.normalize()),
                "normalized_unit": it.normalized_unit,
                "baseline_unit_price_pkr": _q2(b_unit_price),
                "current_unit_price_pkr": _q2(c_unit_price),
                "baseline_cost_minor": _to_minor(b_cost),
                "baseline_cost_pkr": _q2(b_cost),
                "current_cost_minor": _to_minor(c_cost),
                "current_cost_pkr": _q2(c_cost),
                "cost_change_minor": _to_minor(delta_cost),
                "cost_change_pkr": _q2(delta_cost),
                "baseline_source_reference": obs_b.source_reference or (doc_b.document_title if doc_b else None),
                "current_source_reference": obs_c.source_reference or (doc_c.document_title if doc_c else None),
                "_delta_dec": delta_cost,
            }
        )

    total_items = len(items)
    matched_count = len(matched_rows)
    coverage_pct = (
        (Decimal(matched_count) / Decimal(total_items) * Decimal("100"))
        if total_items > 0
        else Decimal("0")
    )
    is_complete = total_items > 0 and matched_count == total_items

    base_minor = _to_minor(matched_base_total_dec)
    curr_minor = _to_minor(matched_curr_total_dec)
    add_minor = curr_minor - base_minor

    # Calculate index, inflation, and item percentage-point contributions
    index_exact: Decimal | None = None
    inflation_exact: Decimal | None = None
    if matched_base_total_dec > 0:
        index_exact = (matched_curr_total_dec / matched_base_total_dec) * Decimal("100")
        inflation_exact = index_exact - Decimal("100")

    contributions: list[dict[str, Any]] = []
    for row in matched_rows:
        delta_dec: Decimal = row.pop("_delta_dec")
        pp_contrib = (
            (delta_dec / matched_base_total_dec) * Decimal("100")
            if matched_base_total_dec > 0
            else None
        )
        contributions.append(
            {
                **row,
                "percentage_point_contribution": _q6(pp_contrib) if pp_contrib is not None else None,
                "percentage_point_contribution_display": _q2(pp_contrib) if pp_contrib is not None else None,
            }
        )

    contributions.sort(key=lambda c: abs(c["cost_change_minor"]), reverse=True)

    # Full basket inflation is ONLY reported when coverage == 100%
    full_basket_result: dict[str, Any]
    matched_subset_result: dict[str, Any] | None = None

    if is_complete and index_exact is not None and inflation_exact is not None:
        pp = calculate_purchasing_power(
            baseline_basket_minor=base_minor,
            current_basket_minor=curr_minor,
        )
        full_basket_result = {
            "available": True,
            "label": "Personal grocery basket inflation (not official Pakistan CPI)",
            "baseline_basket_minor": base_minor,
            "baseline_basket_pkr": minor_to_pkr_str(base_minor),
            "current_basket_minor": curr_minor,
            "current_basket_pkr": minor_to_pkr_str(curr_minor),
            "additional_funds_required_minor": add_minor,
            "additional_funds_required_pkr": minor_to_pkr_str(add_minor),
            "basket_index": _q6(index_exact),
            "basket_index_display": _q2(index_exact),
            "personal_inflation_pct": _q6(inflation_exact),
            "personal_inflation_display": _q2(inflation_exact),
            "purchasing_power": pp,
        }
    else:
        full_basket_result = {
            "available": False,
            "label": "Personal grocery basket inflation unavailable (incomplete comparable coverage)",
            "baseline_basket_minor": None,
            "baseline_basket_pkr": None,
            "current_basket_minor": None,
            "current_basket_pkr": None,
            "additional_funds_required_minor": None,
            "additional_funds_required_pkr": None,
            "basket_index": None,
            "basket_index_display": None,
            "personal_inflation_pct": None,
            "personal_inflation_display": None,
            "purchasing_power": None,
        }
        if matched_count > 0 and index_exact is not None and inflation_exact is not None:
            matched_subset_result = {
                "available": True,
                "label": f"Matched-subset personal basket indicator ({matched_count} of {total_items} items — NOT full basket inflation)",
                "matched_item_count": matched_count,
                "total_item_count": total_items,
                "coverage_pct": _q2(coverage_pct),
                "baseline_matched_minor": base_minor,
                "baseline_matched_pkr": minor_to_pkr_str(base_minor),
                "current_matched_minor": curr_minor,
                "current_matched_pkr": minor_to_pkr_str(curr_minor),
                "additional_funds_required_minor": add_minor,
                "additional_funds_required_pkr": minor_to_pkr_str(add_minor),
                "basket_index": _q6(index_exact),
                "basket_index_display": _q2(index_exact),
                "matched_subset_inflation_pct": _q6(inflation_exact),
                "matched_subset_inflation_display": _q2(inflation_exact),
                "purchasing_power": calculate_purchasing_power(
                    baseline_basket_minor=base_minor,
                    current_basket_minor=curr_minor,
                ),
            }

    return {
        "basket_id": basket.id,
        "basket_name": basket.name,
        "version_id": ver.id,
        "version_number": ver.version_number,
        "city_id": ver.city_id,
        "city_name": city.canonical_name if city else ver.city_id,
        "price_source_type": ver.price_source_type,
        "price_kind": ver.price_kind,
        "baseline_date": ver.baseline_date.isoformat(),
        "current_date": eff_curr_date.isoformat(),
        "available_dates": [d.isoformat() for d in avail_dates],
        "coverage": {
            "matched_item_count": matched_count,
            "total_item_count": total_items,
            "coverage_pct": _q2(coverage_pct),
            "is_complete_coverage": is_complete,
            "missing_baseline_items": missing_baseline,
            "missing_current_items": missing_current,
            "incompatible_items": incompatible_items,
        },
        "full_basket": full_basket_result,
        "matched_subset": matched_subset_result,
        "contributions": contributions,
        "methodology_disclaimer": (
            "Personal grocery basket inflation measures cost changes for your fixed household "
            "basket in the selected city and price source. It is NOT Pakistan CPI or an official "
            "national inflation rate."
        ),
    }


def calculate_personal_basket_history(
    db: Session,
    *,
    household_id: str,
    basket_id: str,
    version_id: str | None = None,
) -> dict[str, Any]:
    """Calculate historical personal basket index across all available observation dates for one frozen version."""
    basket = db.scalar(
        select(PersonalBasket).where(
            PersonalBasket.id == basket_id,
            PersonalBasket.household_id == household_id,
        )
    )
    if basket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Personal basket not found.")

    ver_id = version_id or basket.active_version_id
    ver = db.scalar(
        select(PersonalBasketVersion).where(
            PersonalBasketVersion.id == ver_id,
            PersonalBasketVersion.basket_id == basket.id,
        )
    )
    if ver is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Basket version not found.")

    items = db.scalars(
        select(PersonalBasketItem).where(PersonalBasketItem.basket_version_id == ver.id)
    ).all()
    prod_ids = [it.canonical_product_id for it in items]

    avail_dates = [
        r[0]
        for r in db.execute(
            select(PriceObservation.observation_date)
            .where(
                PriceObservation.is_demo.is_(False),
                PriceObservation.city_id == ver.city_id,
                PriceObservation.price_kind == ver.price_kind,
                PriceObservation.canonical_product_id.in_(prod_ids),
            )
            .distinct()
            .order_by(PriceObservation.observation_date.asc())
        ).all()
    ]

    points: list[dict[str, Any]] = []
    for d in avail_dates:
        snap = calculate_personal_basket_index(
            db,
            household_id=household_id,
            basket_id=basket_id,
            version_id=ver.id,
            current_date=d,
        )
        fb = snap["full_basket"]
        points.append(
            {
                "observation_date": d.isoformat(),
                "is_baseline": d == ver.baseline_date,
                "is_complete_coverage": snap["coverage"]["is_complete_coverage"],
                "coverage_pct": snap["coverage"]["coverage_pct"],
                "basket_cost_pkr": fb["current_basket_pkr"] if fb["available"] else None,
                "basket_index_display": fb["basket_index_display"] if fb["available"] else None,
                "personal_inflation_display": fb["personal_inflation_display"] if fb["available"] else None,
            }
        )

    return {
        "basket_id": basket.id,
        "basket_name": basket.name,
        "version_id": ver.id,
        "version_number": ver.version_number,
        "baseline_date": ver.baseline_date.isoformat(),
        "city_id": ver.city_id,
        "price_kind": ver.price_kind,
        "period_count": len(points),
        "points": points,
        "note": (
            "Each point uses identical frozen basket quantities from this version. Missing "
            "coverage periods are shown as unavailable rather than interpolated."
        ),
    }
