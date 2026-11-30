"""Phase 3 financial, unit conversion, multilingual normalization, product matching, and price tests."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.db import Base, create_db_engine, create_session_factory
from app.models.catalog import Brand, ProductVariant
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.seed import seed_reference_data
from app.services.unit_converter import UnitConversionError, UnitConverter
from app.utils.finance import (
    FinancialValidationError,
    compute_daily_allowance_minor,
    compute_normalized_unit_price,
    compute_remaining_budget_minor,
    minor_to_pkr_str,
    pkr_to_minor,
)


def test_financial_precision_and_budget_math() -> None:
    assert pkr_to_minor("185.50") == 18550
    assert minor_to_pkr_str(18550) == "185.50"

    with pytest.raises(FinancialValidationError):
        pkr_to_minor("-10.00")
    with pytest.raises(FinancialValidationError):
        pkr_to_minor("NaN")
    with pytest.raises(FinancialValidationError):
        pkr_to_minor("Infinity")
    with pytest.raises(FinancialValidationError):
        pkr_to_minor("10.125")

    # Allocated 25,000 + adj 2,000 - opening 18,500 - confirmed purchase 1,500 = 7,000
    rem = compute_remaining_budget_minor(2500000, 200000, 1850000, 150000)
    assert rem == 700000
    assert minor_to_pkr_str(rem) == "7000.00"

    # Overspending is allowed as a valid negative shortfall
    shortfall = compute_remaining_budget_minor(2500000, 0, 2650000, 0)
    assert shortfall == -150000
    assert compute_daily_allowance_minor(shortfall, 12) == 0

    # Lahore demo check: 6,500 / 12 = 541.67
    assert minor_to_pkr_str(compute_daily_allowance_minor(650000, 12) or 0) == "541.67"


def test_unit_converter_exact_and_rejections() -> None:
    conv = UnitConverter()
    assert conv.to_canonical(1000, "g").normalized_quantity == Decimal("1")
    assert conv.to_canonical(500, "g").normalized_quantity == Decimal("0.5")
    assert conv.to_canonical(1000, "ml").normalized_quantity == Decimal("1")
    assert conv.to_canonical(1, "dozen").normalized_quantity == Decimal("12")
    assert conv.to_canonical(2, "darjan").normalized_quantity == Decimal("24")

    mp = conv.parse_multipack("6 x 500 ml")
    assert mp.normalized_quantity == Decimal("3")
    assert mp.normalized_unit == "L"
    assert mp.package_count == 6

    for bad_call in (
        lambda: conv.convert(1, "kg", "L"),
        lambda: conv.convert(12, "unit", "kg"),
        lambda: conv.to_canonical(-2, "kg"),
        lambda: conv.to_canonical(0, "kg"),
        lambda: conv.to_canonical(1, "packet"),
    ):
        with pytest.raises(UnitConversionError):
            bad_call()


def test_normalized_unit_prices() -> None:
    conv = UnitConverter()
    # PKR 180 for 1 kg -> 180/kg
    assert compute_normalized_unit_price(18000, conv.to_canonical(1, "kg").normalized_quantity) == Decimal("180.0000")
    # PKR 100 for 500 g -> 200/kg
    assert compute_normalized_unit_price(10000, conv.to_canonical(500, "g").normalized_quantity) == Decimal("200.0000")
    # PKR 300 for 12 eggs -> 25/egg
    assert compute_normalized_unit_price(30000, conv.to_canonical(1, "dozen").normalized_quantity) == Decimal("25.0000")
    # PKR 2500 for 5 L -> 500/L
    assert compute_normalized_unit_price(250000, conv.to_canonical(5, "L").normalized_quantity) == Decimal("500.0000")


def test_multilingual_normalization_and_product_matching(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'match.db').as_posix()}")
    Base.metadata.create_all(engine)
    sf = create_session_factory(engine)
    normalizer = ProductNormalizer()
    matcher = ProductMatcher(normalizer)

    try:
        with sf() as db:
            seed_reference_data(db)
            brand = Brand(canonical_name="DemoBrand", normalized_name="demobrand")
            db.add(brand)
            db.flush()
            variant = ProductVariant(
                canonical_product_id="white_sugar",
                brand_id=brand.id,
                variant_name="DemoBrand White Sugar 1 kg",
                package_quantity=Decimal("1"),
                package_unit="kg",
                normalized_quantity=Decimal("1"),
                normalized_unit="kg",
                barcode="8961000123456",
            )
            db.add(variant)
            db.commit()

            # Normalization checks
            n1 = normalizer.normalize("  SUGAR 1 KG  ")
            assert n1.normalized_text == "sugar 1 kg"
            assert n1.normalized_quantity == Decimal("1")

            n2 = normalizer.normalize("چینی ۱ کلو")
            assert n2.normalized_quantity == Decimal("1")
            assert n2.normalized_unit == "kg"

            n3 = normalizer.normalize("Anday 1 Darjan")
            assert n3.normalized_quantity == Decimal("12")
            assert n3.normalized_unit == "unit"

            # 1. Exact barcode match
            m_bar = matcher.match(db, "Any Label", barcode="8961000123456")
            assert m_bar.match_classification == "EXACT_VARIANT"
            assert m_bar.matched_variant_id == variant.id

            # 2. English, Urdu, Roman Urdu aliases
            assert matcher.match(db, "White Sugar 1 kg").candidate_product_ids == ["white_sugar"]
            assert matcher.match(db, "چینی ۱ کلو").candidate_product_ids == ["white_sugar"]
            assert matcher.match(db, "Cheeni 1000gm").candidate_product_ids == ["white_sugar"]

            # 3. Different brand classified as comparable commodity requiring confirmation
            m_brand = matcher.match(db, "White Sugar 1 kg", brand_name="OtherBrand")
            assert m_brand.match_classification == "COMPARABLE_COMMODITY"
            assert m_brand.requires_confirmation is True

            # 4. Conflicting attributes: fresh vs powdered milk, oil vs ghee, basmati vs irri
            m_milk = matcher.match(db, "Powdered Doodh 1 L")
            assert m_milk.match_classification in {"INCOMPATIBLE", "POSSIBLE_MATCH", "UNMATCHED"}
            if m_milk.match_classification == "INCOMPATIBLE":
                assert "milk_form_conflict" in m_milk.conflicting_attributes

            m_oil_ghee = matcher.match(db, "Cooking Oil Ghee 1 kg")
            assert m_oil_ghee.requires_confirmation is True

            # 5. Ambiguous flour spec
            m_flour = matcher.match(db, "Aata 20KG")
            assert m_flour.match_classification == "POSSIBLE_MATCH"
            assert m_flour.requires_confirmation is True

            # 6. Missing package quantity
            m_missing = matcher.match(db, "Cheeni")
            assert "package_quantity" in m_missing.missing_attributes
            assert m_missing.requires_confirmation is True

            # 7. Unmatched product
            m_unmatched = matcher.match(db, "Quantum Spaceship Widget 99")
            assert m_unmatched.match_classification == "UNMATCHED"
    finally:
        engine.dispose()
