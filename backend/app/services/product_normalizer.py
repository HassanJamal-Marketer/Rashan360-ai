"""Multilingual ProductNormalizer supporting English, Urdu, and Roman Urdu."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from app.services.unit_converter import UnitConversionError, UnitConverter

URDU_ARABIC_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

PUNCT_RE = re.compile(r"[^\w\s\u0600-\u06FF\.]", re.UNICODE)
WHITESPACE_RE = re.compile(r"\s+")

MULTIPACK_INLINE_RE = re.compile(
    r"(?P<count>\d+)\s*[xX×\*]\s*(?P<qty>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>kg|kgs|kilo|kilogram|g|gm|gms|gram|grams|ml|l|ltr|ltrs|liter|litre|pc|pcs|piece|pieces|dozen|darjan|کلوگرام|کلو|گرام|ملی لیٹر|لیٹر|درجن|عدد)\b",
    re.IGNORECASE | re.UNICODE,
)

SINGLE_QTY_RE = re.compile(
    r"(?P<qty>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>kg|kgs|kilo|kilogram|g|gm|gms|gram|grams|ml|l|ltr|ltrs|liter|litre|pc|pcs|piece|pieces|dozen|darjan|کلوگرام|کلو|گرام|ملی لیٹر|لیٹر|درجن|عدد)(?=\s|$)",
    re.IGNORECASE | re.UNICODE,
)


@dataclass(frozen=True)
class NormalizedProductInput:
    original_text: str
    normalized_text: str
    product_query: str
    extracted_quantity: Decimal | None
    extracted_unit: str | None
    normalized_quantity: Decimal | None
    normalized_unit: str | None
    package_count: int
    dimension: str | None


class ProductNormalizer:
    """Normalize multilingual grocery text without dropping brand/grade/spec tokens."""

    def __init__(self, converter: UnitConverter | None = None) -> None:
        self._converter = converter or UnitConverter()

    def normalize(self, text: str) -> NormalizedProductInput:
        original = text
        cleaned = unicodedata.normalize("NFC", text).translate(URDU_ARABIC_DIGITS)
        cleaned = PUNCT_RE.sub(" ", cleaned)
        cleaned = WHITESPACE_RE.sub(" ", cleaned).strip().lower()

        extracted_qty: Decimal | None = None
        extracted_unit: str | None = None
        norm_qty: Decimal | None = None
        norm_unit: str | None = None
        package_count = 1
        dimension: str | None = None
        product_query = cleaned

        # 1. Try unambiguous multipack first (e.g. 'milk 6 x 500 ml')
        multi = MULTIPACK_INLINE_RE.search(cleaned)
        if multi:
            count = int(multi.group("count"))
            qty = Decimal(multi.group("qty"))
            unit = multi.group("unit").strip()
            try:
                converted = self._converter.to_canonical(qty, unit, package_count=count)
                extracted_qty = qty
                extracted_unit = unit
                norm_qty = converted.normalized_quantity
                norm_unit = converted.normalized_unit
                package_count = count
                dimension = converted.dimension
                product_query = WHITESPACE_RE.sub(
                    " ", cleaned[: multi.start()] + " " + cleaned[multi.end() :]
                ).strip()
            except UnitConversionError:
                pass
        else:
            # 2. Try single quantity + unit expression (e.g. 'Cheeni 1000gm', 'چینی ۱ کلو')
            single = SINGLE_QTY_RE.search(cleaned)
            if single:
                qty = Decimal(single.group("qty"))
                unit = single.group("unit").strip()
                try:
                    converted = self._converter.to_canonical(qty, unit)
                    extracted_qty = qty
                    extracted_unit = unit
                    norm_qty = converted.normalized_quantity
                    norm_unit = converted.normalized_unit
                    dimension = converted.dimension
                    product_query = WHITESPACE_RE.sub(
                        " ", cleaned[: single.start()] + " " + cleaned[single.end() :]
                    ).strip()
                except UnitConversionError:
                    pass

        return NormalizedProductInput(
            original_text=original,
            normalized_text=cleaned,
            product_query=product_query,
            extracted_quantity=extracted_qty,
            extracted_unit=extracted_unit,
            normalized_quantity=norm_qty,
            normalized_unit=norm_unit,
            package_count=package_count,
            dimension=dimension,
        )
