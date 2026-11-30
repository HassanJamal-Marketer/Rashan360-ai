"""Deterministic whole-package and exact bounded-DP mixed-package calculator."""

from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP

from app.optimization.models import (
    MAX_DP_STATES,
    MAX_CANDIDATE_OFFERS_PER_PRODUCT,
    QTY_SCALE,
    CandidateOffer,
    ItemPackagePlan,
    PackageAllocation,
    SolverStatus,
)


def _to_scaled(qty: Decimal) -> int:
    return int((qty * Decimal(QTY_SCALE)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _from_scaled(val: int) -> Decimal:
    return (Decimal(val) / Decimal(QTY_SCALE)).quantize(Decimal("0.0001"))


class PackageCalculator:
    """Computes exact whole-package counts, excess quantities, and optimal mixed-package combinations."""

    def calculate_single_offer(
        self,
        offer: CandidateOffer,
        required_qty_normalized: Decimal,
        required_qty_original: Decimal,
        required_unit_original: str,
        *,
        is_conditional: bool = False,
    ) -> ItemPackagePlan:
        if offer.normalized_quantity <= 0:
            raise ValueError("Offer normalized_quantity must be positive.")
        if required_qty_normalized <= 0:
            raise ValueError("Required quantity must be positive.")

        if offer.is_variable_weight:
            # Variable weight explicitly supported by source
            ratio = required_qty_normalized / offer.normalized_quantity
            total_cost = int((Decimal(offer.amount_minor) * ratio).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            purchased_qty = required_qty_normalized
            pkg_count = 1
        else:
            req_scaled = _to_scaled(required_qty_normalized)
            pkg_scaled = _to_scaled(offer.normalized_quantity)
            pkg_count = math.ceil(req_scaled / pkg_scaled)
            # Respect minimum quantity requirement if present (in package counts)
            if offer.minimum_quantity is not None and offer.minimum_quantity > Decimal("1"):
                min_pkgs = math.ceil(float(offer.minimum_quantity))
                if pkg_count < min_pkgs:
                    pkg_count = min_pkgs
            purchased_qty = (offer.normalized_quantity * Decimal(pkg_count)).quantize(Decimal("0.0001"))
            total_cost = offer.amount_minor * pkg_count

        excess_qty = max(Decimal("0"), (purchased_qty - required_qty_normalized).quantize(Decimal("0.0001")))
        alloc = PackageAllocation(
            observation_id=offer.observation_id,
            store_key=offer.store_key,
            store_name=offer.store_name,
            retailer_name=offer.retailer_name,
            canonical_product_id=offer.canonical_product_id,
            original_product_name=offer.original_product_name,
            brand_name=offer.brand_name,
            source_type=offer.price_kind,
            source_reference=offer.source_reference,
            product_url=offer.product_url,
            observation_date=offer.observation_date,
            location_scope=offer.location_scope,
            availability_status=offer.availability_status,
            offer_conditions=offer.offer_conditions,
            is_conditional=is_conditional,
            package_quantity=offer.package_quantity,
            package_unit=offer.package_unit,
            normalized_package_quantity=offer.normalized_quantity,
            normalized_unit=offer.normalized_unit,
            package_count=pkg_count,
            purchased_quantity=purchased_qty,
            package_price_minor=offer.amount_minor,
            total_cost_minor=total_cost,
            normalized_unit_price=offer.normalized_unit_price,
        )
        return ItemPackagePlan(
            product_id=offer.canonical_product_id,
            required_quantity=required_qty_original,
            required_unit=required_unit_original,
            normalized_required_quantity=required_qty_normalized,
            normalized_unit=offer.normalized_unit,
            purchased_quantity=purchased_qty,
            excess_quantity=excess_qty,
            total_cost_minor=total_cost,
            allocations=[alloc],
            is_mixed_packages=False,
            solver_status="OPTIMAL",
        )

    def optimize_mixed_packages(
        self,
        offers: list[tuple[CandidateOffer, bool]],
        required_qty_normalized: Decimal,
        required_qty_original: Decimal,
        required_unit_original: str,
    ) -> ItemPackagePlan:
        """Exact bounded Dynamic Programming over compatible offers (e.g. 3kg sugar -> 1x2kg + 1x1kg = PKR 510).

        Uses exact integer-scaled quantities and integer paisa costs. Falls back to best single-offer
        ceiling if DP state space exceeds MAX_DP_STATES (marking status FEASIBLE_NOT_PROVEN_OPTIMAL).
        """
        if not offers:
            raise ValueError("No eligible offers provided.")

        pruned = False
        working = offers
        if len(working) > MAX_CANDIDATE_OFFERS_PER_PRODUCT:
            working = sorted(working, key=lambda x: x[0].normalized_unit_price)[:MAX_CANDIDATE_OFFERS_PER_PRODUCT]
            pruned = True

        # Always compute best single-offer baseline (handles variable-weight & large-state fallback)
        best_single: ItemPackagePlan | None = None
        for off, is_cond in working:
            plan = self.calculate_single_offer(
                off,
                required_qty_normalized,
                required_qty_original,
                required_unit_original,
                is_conditional=is_cond,
            )
            if best_single is None or (
                plan.total_cost_minor,
                plan.excess_quantity,
            ) < (
                best_single.total_cost_minor,
                best_single.excess_quantity,
            ):
                best_single = plan

        # Filter to fixed-package offers with no minimum_quantity > 1 for unbounded DP
        fixed_offers = [
            (off, is_cond)
            for off, is_cond in working
            if not off.is_variable_weight
            and (off.minimum_quantity is None or off.minimum_quantity <= Decimal("1"))
        ]
        if len(fixed_offers) <= 1:
            assert best_single is not None
            if pruned:
                best_single.solver_status = "FEASIBLE_NOT_PROVEN_OPTIMAL"
            return best_single

        # Compute GCD of scaled quantities to keep DP table tiny and exact!
        req_scaled = _to_scaled(required_qty_normalized)
        pkg_scaled_list = [_to_scaled(off.normalized_quantity) for off, _ in fixed_offers]
        g = req_scaled
        for ps in pkg_scaled_list:
            g = math.gcd(g, ps)
        if g <= 0:
            g = 1

        req_units = req_scaled // g
        pkg_units = [ps // g for ps in pkg_scaled_list]
        max_pkg = max(pkg_units)
        # Any optimal cover of req_units never exceeds req_units + max_pkg - 1
        upper = req_units + max_pkg - 1

        if upper > MAX_DP_STATES:
            assert best_single is not None
            best_single.solver_status = "FEASIBLE_NOT_PROVEN_OPTIMAL"
            return best_single

        INF = 10**18
        dp_cost = [INF] * (upper + 1)
        dp_prev: list[tuple[int, int] | None] = [None] * (upper + 1)
        dp_cost[0] = 0

        for idx, (off, _) in enumerate(fixed_offers):
            w = pkg_units[idx]
            c = off.amount_minor
            for q in range(w, upper + 1):
                cand = dp_cost[q - w] + c
                if cand < dp_cost[q]:
                    dp_cost[q] = cand
                    dp_prev[q] = (q - w, idx)

        # Pick lowest cost among all q >= req_units; tie-break by lowest excess (smallest q)
        best_q = -1
        best_c = INF
        for q in range(req_units, upper + 1):
            if dp_cost[q] < best_c:
                best_c = dp_cost[q]
                best_q = q

        assert best_single is not None
        if best_q == -1 or best_c > best_single.total_cost_minor:
            if pruned:
                best_single.solver_status = "FEASIBLE_NOT_PROVEN_OPTIMAL"
            return best_single

        # Reconstruct package counts per offer index
        counts: dict[int, int] = {}
        cur = best_q
        while cur > 0:
            step = dp_prev[cur]
            assert step is not None
            prev_q, idx = step
            counts[idx] = counts.get(idx, 0) + 1
            cur = prev_q

        allocs: list[PackageAllocation] = []
        total_purchased = Decimal("0")
        for idx, cnt in sorted(counts.items()):
            off, is_cond = fixed_offers[idx]
            p_qty = (off.normalized_quantity * Decimal(cnt)).quantize(Decimal("0.0001"))
            total_purchased += p_qty
            allocs.append(
                PackageAllocation(
                    observation_id=off.observation_id,
                    store_key=off.store_key,
                    store_name=off.store_name,
                    retailer_name=off.retailer_name,
                    canonical_product_id=off.canonical_product_id,
                    original_product_name=off.original_product_name,
                    brand_name=off.brand_name,
                    source_type=off.price_kind,
                    source_reference=off.source_reference,
                    product_url=off.product_url,
                    observation_date=off.observation_date,
                    location_scope=off.location_scope,
                    availability_status=off.availability_status,
                    offer_conditions=off.offer_conditions,
                    is_conditional=is_cond,
                    package_quantity=off.package_quantity,
                    package_unit=off.package_unit,
                    normalized_package_quantity=off.normalized_quantity,
                    normalized_unit=off.normalized_unit,
                    package_count=cnt,
                    purchased_quantity=p_qty,
                    package_price_minor=off.amount_minor,
                    total_cost_minor=off.amount_minor * cnt,
                    normalized_unit_price=off.normalized_unit_price,
                )
            )

        excess = max(Decimal("0"), (total_purchased - required_qty_normalized).quantize(Decimal("0.0001")))
        status: SolverStatus = "FEASIBLE_NOT_PROVEN_OPTIMAL" if pruned else "OPTIMAL"

        # If DP tied on cost with single-offer and single-offer had less excess, prefer single
        if best_c == best_single.total_cost_minor and best_single.excess_quantity < excess:
            if pruned:
                best_single.solver_status = "FEASIBLE_NOT_PROVEN_OPTIMAL"
            return best_single

        return ItemPackagePlan(
            product_id=fixed_offers[0][0].canonical_product_id,
            required_quantity=required_qty_original,
            required_unit=required_unit_original,
            normalized_required_quantity=required_qty_normalized,
            normalized_unit=fixed_offers[0][0].normalized_unit,
            purchased_quantity=total_purchased.quantize(Decimal("0.0001")),
            excess_quantity=excess,
            total_cost_minor=best_c,
            allocations=allocs,
            is_mixed_packages=len(allocs) > 1,
            solver_status=status,
        )
