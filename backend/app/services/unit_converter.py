"""Deterministic UnitConverter service for mass, volume, and count dimensions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from app.utils.finance import parse_decimal

UNIT_MAP: dict[str, tuple[str, str, Decimal]] = {
    # Mass -> canonical 'kg'
    "g": ("mass", "kg", Decimal("0.001")),
    "gm": ("mass", "kg", Decimal("0.001")),
    "gms": ("mass", "kg", Decimal("0.001")),
    "gram": ("mass", "kg", Decimal("0.001")),
    "grams": ("mass", "kg", Decimal("0.001")),
    "گرام": ("mass", "kg", Decimal("0.001")),
    "kg": ("mass", "kg", Decimal("1")),
    "kgs": ("mass", "kg", Decimal("1")),
    "kilo": ("mass", "kg", Decimal("1")),
    "kilogram": ("mass", "kg", Decimal("1")),
    "kilograms": ("mass", "kg", Decimal("1")),
    "کلو": ("mass", "kg", Decimal("1")),
    "کلوگرام": ("mass", "kg", Decimal("1")),
    # Volume -> canonical 'L'
    "ml": ("volume", "L", Decimal("0.001")),
    "milliliter": ("volume", "L", Decimal("0.001")),
    "milliliters": ("volume", "L", Decimal("0.001")),
    "millilitre": ("volume", "L", Decimal("0.001")),
    "ملی لیٹر": ("volume", "L", Decimal("0.001")),
    "l": ("volume", "L", Decimal("1")),
    "ltr": ("volume", "L", Decimal("1")),
    "ltrs": ("volume", "L", Decimal("1")),
    "liter": ("volume", "L", Decimal("1")),
    "liters": ("volume", "L", Decimal("1")),
    "litre": ("volume", "L", Decimal("1")),
    "litres": ("volume", "L", Decimal("1")),
    "لیٹر": ("volume", "L", Decimal("1")),
    # Count -> canonical 'unit'
    "pc": ("count", "unit", Decimal("1")),
    "pcs": ("count", "unit", Decimal("1")),
    "piece": ("count", "unit", Decimal("1")),
    "pieces": ("count", "unit", Decimal("1")),
    "unit": ("count", "unit", Decimal("1")),
    "units": ("count", "unit", Decimal("1")),
    "egg": ("count", "unit", Decimal("1")),
    "eggs": ("count", "unit", Decimal("1")),
    "عدد": ("count", "unit", Decimal("1")),
    "dozen": ("count", "unit", Decimal("12")),
    "doz": ("count", "unit", Decimal("12")),
    "darjan": ("count", "unit", Decimal("12")),
    "درجن": ("count", "unit", Decimal("12")),
}

VAGUE_UNITS = frozenset(
    {
        "packet",
        "packets",
        "pack",
        "packs",
        "pkt",
        "bag",
        "bags",
        "bottle",
        "bottles",
        "carton",
        "cartons",
        "box",
        "boxes",
        "pouch",
        "pouches",
        "jar",
        "tin",
        "پیکٹ",
        "تھیلا",
        "بوتل",
    }
)

MULTIPACK_RE = re.compile(
    r"^\s*(\d+)\s*[xX×\*]\s*(\d+(?:\.\d+)?)\s*([A-Za-z\u0600-\u06FF ]+?)\s*$"
)


class UnitConversionError(ValueError):
    """Raised on invalid, zero/negative, vague, or incompatible unit conversions."""


@dataclass(frozen=True)
class NormalizedMeasurement:
    original_quantity: Decimal
    original_unit: str
    normalized_quantity: Decimal
    normalized_unit: str
    dimension: str
    package_count: int = 1


class UnitConverter:
    """Convert supported mass, volume, and count quantities to canonical base units."""

    @staticmethod
    def _lookup_unit(unit: str) -> tuple[str, str, Decimal]:
        key = " ".join(unit.strip().lower().split())
        if key in VAGUE_UNITS:
            raise UnitConversionError(
                f"Vague package unit '{unit}' has unknown quantity; specify exact weight/volume/count."
            )
        entry = UNIT_MAP.get(key)
        if not entry:
            raise UnitConversionError(f"Unsupported unit: '{unit}'.")
        return entry

    def to_canonical(
        self,
        quantity: Decimal | int | str,
        unit: str,
        *,
        package_count: int = 1,
    ) -> NormalizedMeasurement:
        qty = parse_decimal(quantity, "quantity")
        if qty <= 0:
            raise UnitConversionError("Quantity must be greater than zero.")
        if package_count < 1:
            raise UnitConversionError("package_count must be at least 1.")

        dimension, base_unit, factor = self._lookup_unit(unit)
        normalized = (qty * Decimal(package_count) * factor).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        # Strip trailing insignificant zeros while keeping valid Decimal
        normalized = normalized.normalize() if normalized == normalized.to_integral() else normalized
        return NormalizedMeasurement(
            original_quantity=qty,
            original_unit=unit.strip(),
            normalized_quantity=Decimal(normalized),
            normalized_unit=base_unit,
            dimension=dimension,
            package_count=package_count,
        )

    def convert(
        self,
        quantity: Decimal | int | str,
        from_unit: str,
        to_unit: str,
    ) -> NormalizedMeasurement:
        qty = parse_decimal(quantity, "quantity")
        if qty <= 0:
            raise UnitConversionError("Quantity must be greater than zero.")

        from_dim, _, from_factor = self._lookup_unit(from_unit)
        to_dim, _, to_factor = self._lookup_unit(to_unit)

        if from_dim != to_dim:
            raise UnitConversionError(
                f"Incompatible unit dimensions: cannot convert {from_dim} ('{from_unit}') to {to_dim} ('{to_unit}')."
            )

        converted = ((qty * from_factor) / to_factor).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        return NormalizedMeasurement(
            original_quantity=qty,
            original_unit=from_unit.strip(),
            normalized_quantity=converted,
            normalized_unit=to_unit.strip(),
            dimension=from_dim,
            package_count=1,
        )

    def parse_multipack(self, expression: str) -> NormalizedMeasurement:
        """Parse unambiguous multipack expressions like '6 x 500 ml' -> 3 L (6 packages)."""
        match = MULTIPACK_RE.match(expression.strip())
        if not match:
            raise UnitConversionError(
                f"Not an unambiguous multipack expression: '{expression}'."
            )
        count = int(match.group(1))
        per_pkg_qty = Decimal(match.group(2))
        per_pkg_unit = match.group(3).strip()
        return self.to_canonical(per_pkg_qty, per_pkg_unit, package_count=count)
