"""Separate PBS Statistical Market Benchmark Comparison.

Rules:
- Strictly separate from Layer 3 legal notified-price verification.
- Uses authentic PBS observations (PBS_MINIMUM, PBS_AVERAGE, PBS_MAXIMUM) available ON OR BEFORE receipt_date.
- NEVER uses future observations as if they were available at purchase time.
- NEVER invents a minimum or maximum if only an average is published.
- ALWAYS labeled "Statistical market benchmark" — NEVER proof of illegal overcharging.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.pricing import PriceObservation
from app.services.unit_converter import UnitConversionError, UnitConverter
from app.utils.finance import minor_to_pkr_str

PBSBenchmarkClassification = Literal[
    "BELOW_SURVEYED_RANGE",
    "WITHIN_SURVEYED_RANGE",
    "ABOVE_SURVEYED_RANGE",
    "ABOVE_PBS_AVERAGE",
    "BELOW_PBS_AVERAGE",
    "INSUFFICIENT_BENCHMARK_DATA",
]


@dataclass(frozen=True)
class PBSBenchmarkResult:
    label: str
    classification: PBSBenchmarkClassification
    receipt_item_id: str | None
    product_name: str
    canonical_product_id: str | None
    city_id: str
    observation_date: str | None
    comparison_unit: str | None
    receipt_normalized_price_minor: int | None
    pbs_min_minor: int | None
    pbs_avg_minor: int | None
    pbs_max_minor: int | None
    difference_from_average_minor: int | None
    source_observation_ids: list[str]
    disclaimer: str
    explanation: str

    def to_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "classification": self.classification,
            "receipt_item_id": self.receipt_item_id,
            "product_name": self.product_name,
            "canonical_product_id": self.canonical_product_id,
            "city_id": self.city_id,
            "observation_date": self.observation_date,
            "comparison_unit": self.comparison_unit,
            "receipt_normalized_price_minor": self.receipt_normalized_price_minor,
            "receipt_normalized_price_pkr": (
                minor_to_pkr_str(self.receipt_normalized_price_minor)
                if self.receipt_normalized_price_minor is not None
                else None
            ),
            "pbs_min_minor": self.pbs_min_minor,
            "pbs_min_pkr": minor_to_pkr_str(self.pbs_min_minor) if self.pbs_min_minor is not None else None,
            "pbs_avg_minor": self.pbs_avg_minor,
            "pbs_avg_pkr": minor_to_pkr_str(self.pbs_avg_minor) if self.pbs_avg_minor is not None else None,
            "pbs_max_minor": self.pbs_max_minor,
            "pbs_max_pkr": minor_to_pkr_str(self.pbs_max_minor) if self.pbs_max_minor is not None else None,
            "difference_from_average_minor": self.difference_from_average_minor,
            "difference_from_average_pkr": (
                minor_to_pkr_str(self.difference_from_average_minor)
                if self.difference_from_average_minor is not None
                else None
            ),
            "source_observation_ids": self.source_observation_ids,
            "disclaimer": self.disclaimer,
            "explanation": self.explanation,
        }


def classify_against_pbs_values(
    *,
    receipt_unit_price_minor: int,
    pbs_min_minor: int | None,
    pbs_avg_minor: int | None,
    pbs_max_minor: int | None,
    unit: str,
) -> tuple[PBSBenchmarkClassification, int | None, str]:
    """Pure deterministic classifier for both authentic DB records and isolated synthetic fixtures."""
    diff_avg = (
        receipt_unit_price_minor - pbs_avg_minor
        if pbs_avg_minor is not None
        else None
    )

    if pbs_min_minor is not None and pbs_max_minor is not None:
        if receipt_unit_price_minor < pbs_min_minor:
            cls: PBSBenchmarkClassification = "BELOW_SURVEYED_RANGE"
            detail = (
                f"Receipt price (PKR {minor_to_pkr_str(receipt_unit_price_minor)}/{unit}) is below the "
                f"PBS surveyed market range (PKR {minor_to_pkr_str(pbs_min_minor)}–{minor_to_pkr_str(pbs_max_minor)}/{unit})."
            )
        elif receipt_unit_price_minor > pbs_max_minor:
            cls = "ABOVE_SURVEYED_RANGE"
            detail = (
                f"Receipt price (PKR {minor_to_pkr_str(receipt_unit_price_minor)}/{unit}) is above the "
                f"PBS surveyed market range (PKR {minor_to_pkr_str(pbs_min_minor)}–{minor_to_pkr_str(pbs_max_minor)}/{unit}). "
                "This is a statistical market observation and NOT proof of illegal overcharging."
            )
        else:
            cls = "WITHIN_SURVEYED_RANGE"
            detail = (
                f"Receipt price (PKR {minor_to_pkr_str(receipt_unit_price_minor)}/{unit}) is within the "
                f"PBS surveyed market range (PKR {minor_to_pkr_str(pbs_min_minor)}–{minor_to_pkr_str(pbs_max_minor)}/{unit})."
            )
        if diff_avg is not None:
            sign_word = "above" if diff_avg > 0 else ("below" if diff_avg < 0 else "equal to")
            detail += f" It is PKR {minor_to_pkr_str(abs(diff_avg))}/{unit} {sign_word} the PBS surveyed average."
        return cls, diff_avg, detail

    if pbs_avg_minor is not None:
        if receipt_unit_price_minor > pbs_avg_minor:
            cls = "ABOVE_PBS_AVERAGE"
            detail = (
                f"Receipt price (PKR {minor_to_pkr_str(receipt_unit_price_minor)}/{unit}) is "
                f"PKR {minor_to_pkr_str(receipt_unit_price_minor - pbs_avg_minor)}/{unit} above the PBS surveyed average "
                f"(PKR {minor_to_pkr_str(pbs_avg_minor)}/{unit}). Statistical benchmark only — not a legal price limit."
            )
        else:
            cls = "BELOW_PBS_AVERAGE"
            detail = (
                f"Receipt price (PKR {minor_to_pkr_str(receipt_unit_price_minor)}/{unit}) is at or below the "
                f"PBS surveyed average (PKR {minor_to_pkr_str(pbs_avg_minor)}/{unit})."
            )
        return cls, diff_avg, detail

    return (
        "INSUFFICIENT_BENCHMARK_DATA",
        None,
        "No published PBS statistical reference is available for this product, city, and date.",
    )


class PBSBenchmarkService:
    """Compare a confirmed receipt item against authentic PBS statistical market observations."""

    DISCLAIMER = (
        "Statistical market benchmark only (Pakistan Bureau of Statistics weekly survey). "
        "An above-average or above-range price is NOT proof of illegal overcharging."
    )

    def __init__(self) -> None:
        self._converter = UnitConverter()

    def compare_item(
        self,
        db: Session,
        *,
        receipt_item_id: str | None,
        product_name: str,
        canonical_product_id: str | None,
        city_id: str,
        receipt_date: date,
        quantity: Decimal,
        unit: str,
        line_total_minor: int,
    ) -> PBSBenchmarkResult:
        if not canonical_product_id:
            return PBSBenchmarkResult(
                label="Statistical market benchmark",
                classification="INSUFFICIENT_BENCHMARK_DATA",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=None,
                city_id=city_id,
                observation_date=None,
                comparison_unit=None,
                receipt_normalized_price_minor=None,
                pbs_min_minor=None,
                pbs_avg_minor=None,
                pbs_max_minor=None,
                difference_from_average_minor=None,
                source_observation_ids=[],
                disclaimer=self.DISCLAIMER,
                explanation="Product is not yet matched to a canonical PBS staple commodity.",
            )

        try:
            conv = self._converter.to_canonical(quantity, unit)
        except UnitConversionError:
            return PBSBenchmarkResult(
                label="Statistical market benchmark",
                classification="INSUFFICIENT_BENCHMARK_DATA",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                city_id=city_id,
                observation_date=None,
                comparison_unit=None,
                receipt_normalized_price_minor=None,
                pbs_min_minor=None,
                pbs_avg_minor=None,
                pbs_max_minor=None,
                difference_from_average_minor=None,
                source_observation_ids=[],
                disclaimer=self.DISCLAIMER,
                explanation=f"Unit '{unit}' cannot be normalized for PBS statistical comparison.",
            )

        # Select latest authentic PBS observation ON OR BEFORE receipt_date (never future!)
        latest_date = db.scalar(
            select(PriceObservation.observation_date)
            .where(
                PriceObservation.canonical_product_id == canonical_product_id,
                PriceObservation.city_id == city_id,
                PriceObservation.price_kind.in_(("PBS_MINIMUM", "PBS_AVERAGE", "PBS_MAXIMUM")),
                PriceObservation.normalized_unit == conv.normalized_unit,
                PriceObservation.observation_date <= receipt_date,
                PriceObservation.is_demo.is_(False),
            )
            .order_by(PriceObservation.observation_date.desc())
            .limit(1)
        )

        if latest_date is None:
            return PBSBenchmarkResult(
                label="Statistical market benchmark",
                classification="INSUFFICIENT_BENCHMARK_DATA",
                receipt_item_id=receipt_item_id,
                product_name=product_name,
                canonical_product_id=canonical_product_id,
                city_id=city_id,
                observation_date=None,
                comparison_unit=conv.normalized_unit,
                receipt_normalized_price_minor=None,
                pbs_min_minor=None,
                pbs_avg_minor=None,
                pbs_max_minor=None,
                difference_from_average_minor=None,
                source_observation_ids=[],
                disclaimer=self.DISCLAIMER,
                explanation=(
                    f"No authentic PBS observation found for city '{city_id}' on or before {receipt_date.isoformat()}."
                ),
            )

        rows = db.scalars(
            select(PriceObservation).where(
                PriceObservation.canonical_product_id == canonical_product_id,
                PriceObservation.city_id == city_id,
                PriceObservation.price_kind.in_(("PBS_MINIMUM", "PBS_AVERAGE", "PBS_MAXIMUM")),
                PriceObservation.normalized_unit == conv.normalized_unit,
                PriceObservation.observation_date == latest_date,
                PriceObservation.is_demo.is_(False),
            )
        ).all()

        pbs_min: int | None = None
        pbs_avg: int | None = None
        pbs_max: int | None = None
        obs_ids: list[str] = []
        for r in rows:
            obs_ids.append(r.id)
            per_unit_minor = int(
                (Decimal(r.normalized_unit_price) * Decimal("100")).quantize(
                    Decimal("1"), rounding=ROUND_HALF_UP
                )
            )
            if r.price_kind == "PBS_MINIMUM":
                pbs_min = per_unit_minor
            elif r.price_kind == "PBS_AVERAGE":
                pbs_avg = per_unit_minor
            elif r.price_kind == "PBS_MAXIMUM":
                pbs_max = per_unit_minor

        receipt_per_unit_minor = int(
            (Decimal(line_total_minor) / conv.normalized_quantity).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )

        cls, diff_avg, explanation = classify_against_pbs_values(
            receipt_unit_price_minor=receipt_per_unit_minor,
            pbs_min_minor=pbs_min,
            pbs_avg_minor=pbs_avg,
            pbs_max_minor=pbs_max,
            unit=conv.normalized_unit,
        )

        return PBSBenchmarkResult(
            label="Statistical market benchmark",
            classification=cls,
            receipt_item_id=receipt_item_id,
            product_name=product_name,
            canonical_product_id=canonical_product_id,
            city_id=city_id,
            observation_date=latest_date.isoformat(),
            comparison_unit=conv.normalized_unit,
            receipt_normalized_price_minor=receipt_per_unit_minor,
            pbs_min_minor=pbs_min,
            pbs_avg_minor=pbs_avg,
            pbs_max_minor=pbs_max,
            difference_from_average_minor=diff_avg,
            source_observation_ids=obs_ids,
            disclaimer=self.DISCLAIMER,
            explanation=explanation,
        )
