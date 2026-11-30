"""Retail product normalization reusing Phase 3 ProductNormalizer, ProductMatcher, and UnitConverter."""

from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy.orm import Session

from app.ingestion.retailers.base import NormalizedRetailRecord, RawRetailRecord
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.unit_converter import UnitConversionError, UnitConverter
from app.utils.finance import compute_normalized_unit_price, pkr_to_minor

# Explicit formulation guards: never merge incompatible categories
OIL_KEYWORDS = ("cooking oil", "canola oil", "sunflower oil", "soybean oil", "corn oil", "olive oil")
GHEE_KEYWORDS = ("ghee", "banaspati", "banaspti")
POWDER_MILK_KEYWORDS = ("powder", "powdered", "nido", "everyday", "tarang tea whitener", "whitener")
UHT_MILK_KEYWORDS = ("olper", "milkpak", "milk pak", "nurpur", "good milk", "uht", "tetra", "pack", "carton", "box")
FRESH_MILK_KEYWORDS = ("fresh milk", "khula doodh", "un-boiled")
BASMATI_KEYWORDS = ("basmati", "super kernel", "kainat")
IRRI_KEYWORDS = ("irri", "tota", "broken", "sella")
MULTIPACK_RE = re.compile(r"(\d+)\s*[xX×]\s*(\d+(?:\.\d+)?)\s*(kg|g|gm|gms|gram|grams|l|ltr|litre|liter|ml|pcs|pc|units?|eggs?|dozen|dz)\b", re.I)
PACK_OF_RE = re.compile(r"pack\s+of\s+(\d+)\s*[\(\-]?\s*(\d+)?\s*(eggs?|pcs|pc|units?|rolls?)?", re.I)


class RetailNormalizationError(ValueError):
    """Raised when a retail product cannot be safely normalized."""


class RetailProductNormalizer:
    """Normalizes retail catalogue records while preserving brand, variant, and formulation boundaries."""

    def __init__(self) -> None:
        self.converter = UnitConverter()
        self.normalizer = ProductNormalizer(self.converter)
        self.matcher = ProductMatcher(self.normalizer)

    def _extract_package(self, raw: RawRetailRecord) -> tuple[Decimal, str, int]:
        """Extract (package_quantity, package_unit, package_count) safely without guessing from images."""
        if raw.package_quantity is not None and raw.package_unit:
            return raw.package_quantity, raw.package_unit.strip(), max(1, int(raw.package_count or 1))

        text = raw.original_product_name
        # Check explicit multipack like "6 x 1 L"
        m_multi = MULTIPACK_RE.search(text)
        if m_multi:
            count = int(m_multi.group(1))
            per_qty = Decimal(m_multi.group(2))
            unit = m_multi.group(3)
            return per_qty * Decimal(count), unit, count

        # Check "Eggs Pack of 3 (90 Eggs)" or "Pack of 12"
        m_pack = PACK_OF_RE.search(text)
        if m_pack and m_pack.group(2) and m_pack.group(3):
            total_units = Decimal(m_pack.group(2))
            count = int(m_pack.group(1))
            return total_units, "unit", count

        # Check explicit count expression like "12 units" / "12 eggs"
        m_count = re.search(r"\b(\d+(?:\.\d+)?)\s*(units?|eggs?|pcs?)\b", text, re.I)
        if m_count:
            return Decimal(m_count.group(1)), "unit", 1

        parsed = self.normalizer.normalize(text)
        if parsed.extracted_quantity is not None and parsed.extracted_unit is not None:
            return parsed.extracted_quantity, parsed.extracted_unit, max(1, parsed.package_count)

        raise RetailNormalizationError(
            f"Missing package quantity or unit for '{raw.original_product_name}'."
        )

    def _apply_formulation_guard(
        self, raw: RawRetailRecord, candidate_id: str | None
    ) -> tuple[str | None, str, bool]:
        """Prevent unsafe cross-formulation merges (e.g. oil vs ghee, fresh vs powdered/UHT milk, basmati vs IRRI)."""
        low = f"{raw.original_product_name} {raw.specification or ''} {raw.category_hint or ''}".lower()

        # Non-grocery personal care guard (e.g. coconut oil shower gel / hair oil)
        non_grocery_block = (
            "shower gel",
            "shower cream",
            "shampoo",
            "conditioner",
            "lotion",
            "hair oil",
            "baby oil",
            "massage oil",
            "foil",
            "toilet roll",
            "soap",
            "detergent",
            "dishwash",
            "toothpaste",
        )
        if any(tok in low for tok in non_grocery_block):
            return None, "UNMATCHED", True

        # Powdered milk / tea whitener must never merge into fresh_milk or packaged_milk
        if any(k in low for k in POWDER_MILK_KEYWORDS):
            return None, "UNMATCHED", True

        # Coconut milk is not dairy milk
        if "coconut milk" in low:
            return None, "UNMATCHED", True

        # Oil vs Ghee strict separation
        if any(k in low for k in GHEE_KEYWORDS):
            return "vegetable_ghee", "EXACT_MATCH", False
        if any(k in low for k in OIL_KEYWORDS) and "olive" not in low:
            return "cooking_oil", "EXACT_MATCH", False
        if "olive oil" in low:
            return None, "UNMATCHED", True

        # Milk separation: UHT packaged vs fresh loose
        if "milk" in low and "yogurt" not in low and "condensed" not in low:
            if any(k in low for k in FRESH_MILK_KEYWORDS):
                return "fresh_milk", "EXACT_MATCH", False
            if any(k in low for k in UHT_MILK_KEYWORDS):
                return "packaged_milk", "EXACT_MATCH", False

        # Rice grade separation
        if "rice" in low or "chawal" in low:
            if any(k in low for k in BASMATI_KEYWORDS):
                return "basmati_rice", "EXACT_MATCH", False
            if any(k in low for k in IRRI_KEYWORDS):
                return "other_rice", "EXACT_MATCH", False
            return None, "POSSIBLE_MATCH", True

        # Explicit staple checks
        if "sugar" in low or "cheeni" in low:
            if "brown" not in low and "icing" not in low and "cane" not in low:
                return "white_sugar", "EXACT_MATCH", False
            return None, "UNMATCHED", True

        if "atta" in low or "aata" in low or "wheat flour" in low:
            if "besan" not in low and "maida" not in low and "corn flour" not in low:
                return "wheat_flour", "EXACT_MATCH", False
            return None, "UNMATCHED", True

        if "egg" in low or "anday" in low:
            if "noodle" not in low and "pasta" not in low and "mayo" not in low:
                return "eggs", "EXACT_MATCH", False

        if ("tea" in low or "patti" in low) and "green tea" not in low and "ice tea" not in low and "whitener" not in low:
            return "tea", "EXACT_MATCH", False

        if any(k in low for k in ("daal", "dal ", "masoor", "moong", "mash", "lentil")):
            return "lentils", "EXACT_MATCH", False

        if any(k in low for k in ("chana", "chickpea", "kabuli", "daal chana")):
            if "daal chana" in low or "chana dal" in low:
                return "lentils", "EXACT_MATCH", False
            return "chickpeas", "EXACT_MATCH", False

        if candidate_id is None:
            return None, "UNMATCHED", True
        return candidate_id, "POSSIBLE_MATCH", True

    def normalize_record(self, db: Session, raw: RawRetailRecord) -> NormalizedRetailRecord:
        pkg_qty, pkg_unit, pkg_count = self._extract_package(raw)
        try:
            conv = self.converter.to_canonical(pkg_qty, pkg_unit)
        except UnitConversionError as exc:
            raise RetailNormalizationError(str(exc)) from exc

        # Run Phase 3 ProductMatcher, then apply formulation guards
        match_res = self.matcher.match(db, raw.original_product_name)
        top_id = match_res.candidate_product_ids[0] if match_res.candidate_product_ids else None
        top_cls = match_res.match_classification

        guarded_id, guarded_cls, requires_confirm = self._apply_formulation_guard(raw, top_id)
        if guarded_cls == "POSSIBLE_MATCH" and top_cls in {"EXACT_VARIANT", "COMPARABLE_COMMODITY"} and guarded_id == top_id:
            guarded_cls = top_cls
            requires_confirm = match_res.requires_confirmation

        # Validate unit dimension compatibility with canonical product base_unit if matched
        # Note: Pakistani retailers often sell Cooking Oil in "1 kg" pouch/bottle (~1 kg) vs PBS "L";
        # we preserve exact normalized_unit (kg or L) without inventing density conversions.
        amount_minor = pkr_to_minor(raw.advertised_price_pkr)
        regular_minor = pkr_to_minor(raw.regular_price_pkr) if raw.regular_price_pkr is not None else None
        promo_minor = pkr_to_minor(raw.promo_price_pkr) if raw.promo_price_pkr is not None else None
        norm_unit_price = compute_normalized_unit_price(amount_minor, conv.normalized_quantity)

        brand_clean = raw.brand.strip() if raw.brand and raw.brand.strip() else None

        return NormalizedRetailRecord(
            raw=raw,
            canonical_product_id=guarded_id,
            match_classification=guarded_cls,
            match_requires_confirmation=requires_confirm,
            normalized_brand=brand_clean,
            package_quantity=pkg_qty,
            package_unit=pkg_unit,
            package_count=pkg_count,
            normalized_quantity=conv.normalized_quantity,
            normalized_unit=conv.normalized_unit,
            amount_minor=amount_minor,
            regular_amount_minor=regular_minor,
            promo_amount_minor=promo_minor,
            normalized_unit_price=norm_unit_price,
        )
