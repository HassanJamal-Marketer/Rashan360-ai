"""Explicit, versioned PBS city reconciliation and commodity mapping configuration."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.catalog import City

MAPPING_VERSION = "pbs_spi_map_v1"

# Official 17 PBS Weekly SPI cities (codes 01..17) — never merge distinct cities (e.g. Islamabad != Rawalpindi)
PBS_OFFICIAL_CITIES: dict[str, dict[str, str]] = {
    "01": {"id": "islamabad", "canonical_name": "Islamabad", "name_urdu": "اسلام آباد", "province": "ICT"},
    "02": {"id": "rawalpindi", "canonical_name": "Rawalpindi", "name_urdu": "راولپنڈی", "province": "Punjab"},
    "03": {"id": "gujranwala", "canonical_name": "Gujranwala", "name_urdu": "گوجرانوالہ", "province": "Punjab"},
    "04": {"id": "sialkot", "canonical_name": "Sialkot", "name_urdu": "سیالکوٹ", "province": "Punjab"},
    "05": {"id": "lahore", "canonical_name": "Lahore", "name_urdu": "لاہور", "province": "Punjab"},
    "06": {"id": "faisalabad", "canonical_name": "Faisalabad", "name_urdu": "فیصل آباد", "province": "Punjab"},
    "07": {"id": "sargodha", "canonical_name": "Sargodha", "name_urdu": "سرگودھا", "province": "Punjab"},
    "08": {"id": "multan", "canonical_name": "Multan", "name_urdu": "ملتان", "province": "Punjab"},
    "09": {"id": "bahawalpur", "canonical_name": "Bahawalpur", "name_urdu": "بہاولپور", "province": "Punjab"},
    "10": {"id": "karachi", "canonical_name": "Karachi", "name_urdu": "کراچی", "province": "Sindh"},
    "11": {"id": "hyderabad", "canonical_name": "Hyderabad", "name_urdu": "حیدرآباد", "province": "Sindh"},
    "12": {"id": "sukkur", "canonical_name": "Sukkur", "name_urdu": "سکھر", "province": "Sindh"},
    "13": {"id": "larkana", "canonical_name": "Larkana", "name_urdu": "لاڑکانہ", "province": "Sindh"},
    "14": {"id": "peshawar", "canonical_name": "Peshawar", "name_urdu": "پشاور", "province": "Khyber Pakhtunkhwa"},
    "15": {"id": "bannu", "canonical_name": "Bannu", "name_urdu": "بنوں", "province": "Khyber Pakhtunkhwa"},
    "16": {"id": "quetta", "canonical_name": "Quetta", "name_urdu": "کوئٹہ", "province": "Balochistan"},
    "17": {"id": "khuzdar", "canonical_name": "Khuzdar", "name_urdu": "خضدار", "province": "Balochistan"},
}


@dataclass(frozen=True)
class PBSCommodityMapping:
    canonical_product_id: str
    package_quantity: Decimal
    package_unit: str
    match_classification: str = "COMPARABLE_COMMODITY"


# Explicit versioned mapping of PBS Appendix-A grocery item descriptions (lowercased)
PBS_COMMODITY_MAP_V1: dict[str, PBSCommodityMapping] = {
    "wheat flour bag": PBSCommodityMapping("wheat_flour", Decimal("20"), "kg"),
    "rice basmati broken (average quality)": PBSCommodityMapping("basmati_rice", Decimal("1"), "kg"),
    "rice irri-6/9 (sindh/punjab)": PBSCommodityMapping("other_rice", Decimal("1"), "kg"),
    "chicken farm broiler (live)": PBSCommodityMapping("chicken", Decimal("1"), "kg"),
    "milk fresh (un-boiled)": PBSCommodityMapping("fresh_milk", Decimal("1"), "L"),
    "eggs hen (farm)": PBSCommodityMapping("eggs", Decimal("1"), "dozen"),
    "cooking oil dalda or other similar brand (sn), 5 litre tin": PBSCommodityMapping("cooking_oil", Decimal("5"), "L"),
    "vegetable ghee dalda/habib 2.5 kg tin": PBSCommodityMapping("vegetable_ghee", Decimal("2.5"), "kg"),
    "vegetable ghee dalda/habib or other superior quality 1 kg pouch": PBSCommodityMapping("vegetable_ghee", Decimal("1"), "kg"),
    "pulse masoor (washed)": PBSCommodityMapping("lentils", Decimal("1"), "kg"),
    "pulse moong (washed)": PBSCommodityMapping("lentils", Decimal("1"), "kg"),
    "pulse mash (washed)": PBSCommodityMapping("lentils", Decimal("1"), "kg"),
    "pulse gram": PBSCommodityMapping("chickpeas", Decimal("1"), "kg"),
    "potatoes": PBSCommodityMapping("potatoes", Decimal("1"), "kg"),
    "onions": PBSCommodityMapping("onions", Decimal("1"), "kg"),
    "tomatoes": PBSCommodityMapping("tomatoes", Decimal("1"), "kg"),
    "sugar refined": PBSCommodityMapping("white_sugar", Decimal("1"), "kg"),
    "garlic (lehsun)": PBSCommodityMapping("garlic", Decimal("1"), "kg"),
    "tea lipton yellow label 190 gm packet": PBSCommodityMapping("tea", Decimal("190"), "g"),
}


def reconcile_pbs_cities(db: Session, city_codes: list[str]) -> int:
    """Reconcile Phase 3 provisional cities with authentic PBS official city codes."""
    updated = 0
    for code in city_codes:
        meta = PBS_OFFICIAL_CITIES.get(code)
        if not meta:
            continue
        existing = db.get(City, meta["id"])
        if existing:
            if existing.pbs_city_code != code or existing.verification_status != "verified_pbs":
                existing.pbs_city_code = code
                existing.verification_status = "verified_pbs"
                updated += 1
        else:
            db.add(
                City(
                    id=meta["id"],
                    canonical_name=meta["canonical_name"],
                    name_urdu=meta["name_urdu"],
                    province=meta["province"],
                    country="Pakistan",
                    timezone="Asia/Karachi",
                    pbs_city_code=code,
                    verification_status="verified_pbs",
                    is_active=True,
                )
            )
            updated += 1
    db.flush()
    return updated


def map_pbs_commodity(description: str) -> PBSCommodityMapping | None:
    """Look up an explicit versioned PBS commodity mapping (returns None for unmapped/non-grocery rows)."""
    key = " ".join(description.strip().lower().split())
    return PBS_COMMODITY_MAP_V1.get(key)
