"""Priority-ordered, expiry-aware, non-duplicating PantryAllocator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.optimization.rescue.models import (
    NetRequirementItem,
    PantryItemInput,
    RescueRequirementInput,
)
from app.services.unit_converter import UnitConverter
from app.utils.finance import karachi_today

PRIORITY_RANK = {"ESSENTIAL": 0, "IMPORTANT": 1, "OPTIONAL": 2}
_converter = UnitConverter()


def allocate_pantry_to_requirements(
    requirements: list[RescueRequirementInput],
    pantry: list[PantryItemInput],
    *,
    reference_date: date | None = None,
) -> tuple[list[NetRequirementItem], list[str]]:
    """Deduct compatible usable pantry inventory by requirement priority without double-counting.

    - Expired pantry items (expiry_date < today) are excluded with a warning.
    - Unconfirmed usability items are excluded with a confirmation warning.
    - Reserved quantities are deducted before allocating.
    - Never mutates actual pantry inventory records.
    """
    today = reference_date or karachi_today()
    warnings: list[str] = []

    # Pool usable pantry stock by (product_id, normalized_unit)
    usable_pool: dict[tuple[str, str], Decimal] = {}
    for p in pantry:
        if p.expiry_date is not None and p.expiry_date < today:
            warnings.append(
                f"Excluded expired pantry item '{p.product_id}' (expired {p.expiry_date.isoformat()})."
            )
            continue
        if not p.usability_confirmed:
            warnings.append(
                f"Pantry item '{p.product_id}' has unconfirmed usability; confirm before deducting."
            )
            continue
        usable_raw = max(Decimal("0"), p.available_quantity - p.reserved_quantity)
        if usable_raw <= 0:
            continue
        conv = _converter.to_canonical(usable_raw, p.unit)
        key = (p.product_id, conv.normalized_unit)
        usable_pool[key] = usable_pool.get(key, Decimal("0")) + conv.normalized_quantity

    # Sort requirements strictly by priority (ESSENTIAL -> IMPORTANT -> OPTIONAL), then priority_order
    sorted_reqs = sorted(
        requirements,
        key=lambda r: (PRIORITY_RANK[r.priority], r.priority_order, r.product_id),
    )

    net_items: list[NetRequirementItem] = []
    for req in sorted_reqs:
        target_conv = _converter.to_canonical(req.target_quantity, req.unit)
        min_raw = req.min_quantity if req.min_quantity is not None else req.target_quantity
        if min_raw > req.target_quantity:
            min_raw = req.target_quantity
        min_conv = _converter.to_canonical(min_raw, req.unit)

        key = (req.product_id, target_conv.normalized_unit)
        available = usable_pool.get(key, Decimal("0"))
        allocated = min(available, target_conv.normalized_quantity)
        usable_pool[key] = available - allocated

        net_target = max(Decimal("0"), (target_conv.normalized_quantity - allocated).quantize(Decimal("0.0001")))
        net_min = max(Decimal("0"), (min_conv.normalized_quantity - allocated).quantize(Decimal("0.0001")))

        notes: list[str] = []
        if allocated > 0:
            notes.append(
                f"Deducted {allocated.normalize()} {target_conv.normalized_unit} from usable pantry."
            )
        if net_target == 0:
            notes.append("Fully covered by existing pantry inventory.")

        net_items.append(
            NetRequirementItem(
                product_id=req.product_id,
                priority=req.priority,
                priority_order=req.priority_order,
                target_quantity_normalized=target_conv.normalized_quantity,
                min_quantity_normalized=min_conv.normalized_quantity,
                pantry_allocated_normalized=allocated.quantize(Decimal("0.0001")),
                net_target_quantity=net_target,
                net_min_quantity=net_min,
                normalized_unit=target_conv.normalized_unit,
                preferred_brand=req.preferred_brand,
                allow_substitution=req.allow_substitution,
                pantry_notes=notes,
            )
        )

    return net_items, warnings
