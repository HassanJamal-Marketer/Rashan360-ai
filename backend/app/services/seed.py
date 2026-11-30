"""Safe, idempotent reference data seeder for Phase 3 (zero fabricated prices)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import (
    CanonicalProduct,
    City,
    ProductAlias,
    ProductCategory,
)
from app.models.pricing import DataSource

SEED_CITIES: list[dict[str, str]] = [
    {"id": "lahore", "canonical_name": "Lahore", "name_urdu": "لاہور", "province": "Punjab"},
    {"id": "sargodha", "canonical_name": "Sargodha", "name_urdu": "سرگودھا", "province": "Punjab"},
    {"id": "islamabad", "canonical_name": "Islamabad", "name_urdu": "اسلام آباد", "province": "ICT"},
    {"id": "rawalpindi", "canonical_name": "Rawalpindi", "name_urdu": "راولپنڈی", "province": "Punjab"},
    {"id": "karachi", "canonical_name": "Karachi", "name_urdu": "کراچی", "province": "Sindh"},
    {"id": "faisalabad", "canonical_name": "Faisalabad", "name_urdu": "فیصل آباد", "province": "Punjab"},
    {"id": "multan", "canonical_name": "Multan", "name_urdu": "ملتان", "province": "Punjab"},
    {"id": "peshawar", "canonical_name": "Peshawar", "name_urdu": "پشاور", "province": "Khyber Pakhtunkhwa"},
    {"id": "quetta", "canonical_name": "Quetta", "name_urdu": "کوئٹہ", "province": "Balochistan"},
    {"id": "hyderabad", "canonical_name": "Hyderabad", "name_urdu": "حیدرآباد", "province": "Sindh"},
]

SEED_CATEGORIES: list[dict[str, str]] = [
    {"id": "flour_grains", "canonical_name": "Flour and grains", "name_urdu": "آٹا اور اناج"},
    {"id": "rice", "canonical_name": "Rice", "name_urdu": "چاول"},
    {"id": "pulses", "canonical_name": "Pulses", "name_urdu": "دالیں"},
    {"id": "oil_ghee", "canonical_name": "Cooking oil and ghee", "name_urdu": "کوکنگ آئل اور گھی"},
    {"id": "sugar_sweeteners", "canonical_name": "Sugar and sweeteners", "name_urdu": "چینی اور مٹھاس"},
    {"id": "dairy", "canonical_name": "Dairy", "name_urdu": "دودھ اور ڈیری"},
    {"id": "eggs", "canonical_name": "Eggs", "name_urdu": "انڈے"},
    {"id": "meat_poultry", "canonical_name": "Meat and poultry", "name_urdu": "گوشت اور مرغی"},
    {"id": "vegetables", "canonical_name": "Vegetables", "name_urdu": "سبزیاں"},
    {"id": "fruit", "canonical_name": "Fruit", "name_urdu": "پھل"},
    {"id": "spices", "canonical_name": "Spices", "name_urdu": "مصالحہ جات"},
    {"id": "household_essentials", "canonical_name": "Household essentials", "name_urdu": "گھریلو ضروریات"},
    {"id": "other", "canonical_name": "Other", "name_urdu": "دیگر"},
]

SEED_PRODUCTS: list[dict[str, str | None]] = [
    {"id": "wheat_flour", "category_id": "flour_grains", "canonical_name": "Wheat Flour", "name_urdu": "گندم کا آٹا", "product_type": "flour", "specification": "Chakki / standard bag", "grade": "standard", "base_unit": "kg"},
    {"id": "white_sugar", "category_id": "sugar_sweeteners", "canonical_name": "White Sugar", "name_urdu": "سفید چینی", "product_type": "sugar", "specification": "Refined white crystal", "grade": "standard", "base_unit": "kg"},
    {"id": "basmati_rice", "category_id": "rice", "canonical_name": "Basmati Rice", "name_urdu": "باسمتی چاول", "product_type": "rice", "specification": "Super kernel basmati", "grade": "basmati", "base_unit": "kg"},
    {"id": "other_rice", "category_id": "rice", "canonical_name": "Other Rice Varieties", "name_urdu": "دیگر چاول", "product_type": "rice", "specification": "IRRI / broken / sella", "grade": "irri_standard", "base_unit": "kg"},
    {"id": "cooking_oil", "category_id": "oil_ghee", "canonical_name": "Cooking Oil", "name_urdu": "کوکنگ آئل", "product_type": "oil", "specification": "Refined vegetable cooking oil", "grade": "standard", "base_unit": "L"},
    {"id": "vegetable_ghee", "category_id": "oil_ghee", "canonical_name": "Vegetable Ghee", "name_urdu": "بناسپتی گھی", "product_type": "ghee", "specification": "Banaspati ghee", "grade": "standard", "base_unit": "kg"},
    {"id": "fresh_milk", "category_id": "dairy", "canonical_name": "Fresh Milk", "name_urdu": "تازہ دودھ", "product_type": "milk", "specification": "Fresh loose milk", "grade": "fresh", "base_unit": "L"},
    {"id": "packaged_milk", "category_id": "dairy", "canonical_name": "Packaged Milk", "name_urdu": "ڈبہ بند دودھ", "product_type": "milk", "specification": "UHT tetra pack milk", "grade": "uht", "base_unit": "L"},
    {"id": "eggs", "category_id": "eggs", "canonical_name": "Eggs", "name_urdu": "انڈے", "product_type": "eggs", "specification": "Farm hen eggs", "grade": "standard", "base_unit": "unit"},
    {"id": "chicken", "category_id": "meat_poultry", "canonical_name": "Chicken", "name_urdu": "مرغی", "product_type": "poultry", "specification": "Broiler chicken", "grade": "standard", "base_unit": "kg"},
    {"id": "potatoes", "category_id": "vegetables", "canonical_name": "Potatoes", "name_urdu": "آلو", "product_type": "vegetable", "specification": "Fresh potatoes", "grade": "standard", "base_unit": "kg"},
    {"id": "onions", "category_id": "vegetables", "canonical_name": "Onions", "name_urdu": "پیاز", "product_type": "vegetable", "specification": "Fresh onions", "grade": "standard", "base_unit": "kg"},
    {"id": "tomatoes", "category_id": "vegetables", "canonical_name": "Tomatoes", "name_urdu": "ٹماٹر", "product_type": "vegetable", "specification": "Fresh tomatoes", "grade": "standard", "base_unit": "kg"},
    {"id": "garlic", "category_id": "vegetables", "canonical_name": "Garlic", "name_urdu": "لہسن", "product_type": "vegetable", "specification": "Fresh garlic", "grade": "standard", "base_unit": "kg"},
    {"id": "lentils", "category_id": "pulses", "canonical_name": "Lentils", "name_urdu": "دالیں", "product_type": "pulse", "specification": "Masoor / Moong / Mash lentils", "grade": "standard", "base_unit": "kg"},
    {"id": "chickpeas", "category_id": "pulses", "canonical_name": "Chickpeas", "name_urdu": "چنے", "product_type": "pulse", "specification": "White / black chickpeas", "grade": "standard", "base_unit": "kg"},
    {"id": "tea", "category_id": "household_essentials", "canonical_name": "Black Tea", "name_urdu": "چائے کی پتی", "product_type": "tea", "specification": "Loose / packet black tea", "grade": "standard", "base_unit": "kg"},
]

SEED_ALIASES: list[tuple[str, str, str]] = [
    ("wheat_flour", "aata", "roman_urdu"),
    ("wheat_flour", "atta", "roman_urdu"),
    ("wheat_flour", "chakki aata", "roman_urdu"),
    ("wheat_flour", "chakki atta", "roman_urdu"),
    ("wheat_flour", "آٹا", "ur"),
    ("wheat_flour", "flour", "en"),
    ("white_sugar", "sugar", "en"),
    ("white_sugar", "cheeni", "roman_urdu"),
    ("white_sugar", "chini", "roman_urdu"),
    ("white_sugar", "چینی", "ur"),
    ("basmati_rice", "basmati", "en"),
    ("basmati_rice", "super kernel basmati", "en"),
    ("basmati_rice", "chawal basmati", "roman_urdu"),
    ("basmati_rice", "باسمتی چاول", "ur"),
    ("other_rice", "irri rice", "en"),
    ("other_rice", "tota chawal", "roman_urdu"),
    ("other_rice", "sella rice", "en"),
    ("cooking_oil", "oil", "en"),
    ("cooking_oil", "khana pakanay ka tail", "roman_urdu"),
    ("cooking_oil", "تیل", "ur"),
    ("vegetable_ghee", "ghee", "en"),
    ("vegetable_ghee", "banaspati", "roman_urdu"),
    ("vegetable_ghee", "بناسپتی گھی", "ur"),
    ("vegetable_ghee", "گھی", "ur"),
    ("fresh_milk", "doodh", "roman_urdu"),
    ("fresh_milk", "khula doodh", "roman_urdu"),
    ("fresh_milk", "دودھ", "ur"),
    ("packaged_milk", "uht milk", "en"),
    ("packaged_milk", "tetra pack milk", "en"),
    ("packaged_milk", "dabba doodh", "roman_urdu"),
    ("eggs", "anday", "roman_urdu"),
    ("eggs", "anda", "roman_urdu"),
    ("eggs", "انڈے", "ur"),
    ("chicken", "murghi", "roman_urdu"),
    ("chicken", "broiler chicken", "en"),
    ("chicken", "مرغی", "ur"),
    ("potatoes", "aloo", "roman_urdu"),
    ("potatoes", "آلو", "ur"),
    ("onions", "pyaz", "roman_urdu"),
    ("onions", "پیاز", "ur"),
    ("tomatoes", "tamatar", "roman_urdu"),
    ("tomatoes", "ٹماٹر", "ur"),
    ("garlic", "lehsan", "roman_urdu"),
    ("garlic", "لہسن", "ur"),
    ("lentils", "daal", "roman_urdu"),
    ("lentils", "daal masoor", "roman_urdu"),
    ("lentils", "daal moong", "roman_urdu"),
    ("lentils", "دال", "ur"),
    ("chickpeas", "chana", "roman_urdu"),
    ("chickpeas", "channay", "roman_urdu"),
    ("chickpeas", "چنے", "ur"),
    ("tea", "chai", "roman_urdu"),
    ("tea", "patti", "roman_urdu"),
    ("tea", "چائے", "ur"),
]

SEED_DATA_SOURCES: list[dict[str, str | None]] = [
    {
        "id": "pbs_spi",
        "source_name": "Pakistan Bureau of Statistics (PBS) — Weekly SPI",
        "source_type": "official_survey",
        "official_url": "https://www.pbs.gov.pk/price-statistics/",
        "access_method": "scheduled_phase4_parser",
        "verification_status": "official_pending_phase4",
        "access_policy_notes": "Official public statistical bulletins. Surveyed averages are never legal maximums.",
        "freshness_policy": "weekly",
    },
    {
        "id": "punjab_doi",
        "source_name": "Directorate of Industries, Punjab — Official Price Lists",
        "source_type": "official_notification",
        "official_url": "https://doi.punjab.gov.pk/prices",
        "access_method": "scheduled_phase4_parser",
        "verification_status": "official_pending_phase4",
        "access_policy_notes": "District notified maximums apply strictly within their verified jurisdiction and validity dates.",
        "freshness_policy": "daily_or_notification",
    },
    {
        "id": "user_kiryana",
        "source_name": "User-Reported Kiryana Quotations",
        "source_type": "user_quotation",
        "official_url": None,
        "access_method": "manual_user_entry",
        "verification_status": "user_reported",
        "access_policy_notes": "Private to household session by default.",
        "freshness_policy": "quotation_validity",
    },
    {
        "id": "user_receipt",
        "source_name": "User-Confirmed Receipt Observations",
        "source_type": "user_receipt",
        "official_url": None,
        "access_method": "manual_user_entry",
        "verification_status": "user_confirmed",
        "access_policy_notes": "Private to household session; raw images never stored by default.",
        "freshness_policy": "receipt_date",
    },
]


def seed_reference_data(db: Session) -> dict[str, int]:
    """Idempotently seed provisional cities, categories, products, aliases, and data sources."""
    inserted = {"cities": 0, "categories": 0, "products": 0, "aliases": 0, "data_sources": 0}

    for row in SEED_CITIES:
        if not db.get(City, row["id"]):
            db.add(
                City(
                    id=row["id"],
                    canonical_name=row["canonical_name"],
                    name_urdu=row["name_urdu"],
                    province=row["province"],
                    country="Pakistan",
                    timezone="Asia/Karachi",
                    verification_status="provisional",
                    is_active=True,
                )
            )
            inserted["cities"] += 1

    for row in SEED_CATEGORIES:
        if not db.get(ProductCategory, row["id"]):
            db.add(
                ProductCategory(
                    id=row["id"],
                    canonical_name=row["canonical_name"],
                    name_urdu=row["name_urdu"],
                    is_active=True,
                )
            )
            inserted["categories"] += 1

    db.flush()

    for row in SEED_PRODUCTS:
        if not db.get(CanonicalProduct, row["id"]):
            db.add(
                CanonicalProduct(
                    id=row["id"],
                    category_id=str(row["category_id"]),
                    canonical_name=str(row["canonical_name"]),
                    name_urdu=row["name_urdu"],
                    product_type=str(row["product_type"]),
                    specification=row["specification"],
                    grade=row["grade"],
                    base_unit=str(row["base_unit"]),
                    verification_status="provisional",
                    is_active=True,
                )
            )
            inserted["products"] += 1

    db.flush()

    for prod_id, alias_text, lang in SEED_ALIASES:
        norm = " ".join(alias_text.strip().lower().split())
        existing = db.scalar(
            select(ProductAlias).where(
                ProductAlias.canonical_product_id == prod_id,
                ProductAlias.normalized_alias == norm,
            )
        )
        if not existing:
            db.add(
                ProductAlias(
                    canonical_product_id=prod_id,
                    alias=alias_text,
                    normalized_alias=norm,
                    language=lang,
                    source="phase3_seed",
                    verification_status="provisional",
                )
            )
            inserted["aliases"] += 1

    for src in SEED_DATA_SOURCES:
        if not db.get(DataSource, src["id"]):
            db.add(
                DataSource(
                    id=str(src["id"]),
                    source_name=str(src["source_name"]),
                    source_type=str(src["source_type"]),
                    official_url=src["official_url"],
                    access_method=str(src["access_method"]),
                    verification_status=str(src["verification_status"]),
                    access_policy_notes=src["access_policy_notes"],
                    freshness_policy=str(src["freshness_policy"]),
                )
            )
            inserted["data_sources"] += 1

    db.commit()
    return inserted
