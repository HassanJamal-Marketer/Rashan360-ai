"""Retailer connector registry and idempotent verified retailer/store directory seeder."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.retailers.base import RetailerConnector
from app.ingestion.retailers.connectors.avenzo import AvenzoConnector
from app.models.base import utcnow
from app.models.catalog import City, Retailer, Store
from app.models.pricing import DataSource

CONNECTORS: dict[str, type[RetailerConnector]] = {
    "avenzo_lahore": AvenzoConnector,
}


def get_connector(connector_id: str) -> RetailerConnector:
    cls = CONNECTORS.get(connector_id)
    if not cls:
        raise KeyError(
            f"Unknown retailer connector '{connector_id}'. Available: {sorted(CONNECTORS.keys())}"
        )
    return cls()


def list_connectors() -> list[RetailerConnector]:
    return [cls() for cls in CONNECTORS.values()]


def seed_verified_retailer_directory(db: Session) -> dict[str, int]:
    """Idempotently seed audited Phase 5 retailers, verified Lahore stores, and data sources (zero fabricated prices)."""
    created_retailers = 0
    created_stores = 0
    created_sources = 0

    data_sources = [
        {
            "id": "retailer_avenzo",
            "source_name": "Avenzo Lahore Online Grocery (JSON-LD)",
            "source_type": "retailer_catalogue",
            "official_url": "https://www.getavenzo.com/",
            "access_method": "permitted_public_jsonld",
            "verification_status": "retailer_advertised",
            "access_policy_notes": "robots.txt explicitly allows '/' and sitemap.xml. Scoped strictly to Lahore delivery (DELIVERY_AREA_VERIFIED).",
            "freshness_policy": "daily_or_manual",
        },
        {
            "id": "retailer_manual_import",
            "source_name": "Authorized Manual Retailer Catalogue Import",
            "source_type": "retailer_manual",
            "official_url": None,
            "access_method": "authorized_manual_csv_json",
            "verification_status": "manual_retail_import",
            "access_policy_notes": "Dated retailer catalogues imported manually with documented provenance.",
            "freshness_policy": "manual",
        },
    ]
    for ds_data in data_sources:
        if db.get(DataSource, ds_data["id"]) is None:
            db.add(DataSource(**ds_data))
            created_sources += 1

    retailers_spec = [
        {
            "id": "retailer_avenzo",
            "name": "Avenzo",
            "retailer_type": "online_store",
            "website_url": "https://www.getavenzo.com/",
            "access_policy_status": "class_c_permitted_jsonld",
            "verification_status": "online_delivery_verified",
        },
        {
            "id": "retailer_metro",
            "name": "METRO Pakistan",
            "retailer_type": "hypermarket",
            "website_url": "https://www.metro.pk/",
            "access_policy_status": "class_d_manual_import",
            "verification_status": "physical_branch_verified",
        },
        {
            "id": "retailer_alfatah",
            "name": "Al-Fatah",
            "retailer_type": "supermarket",
            "website_url": "https://alfatah.pk/",
            "access_policy_status": "class_d_rate_limited_manual",
            "verification_status": "candidate_not_integrated",
        },
        {
            "id": "retailer_carrefour",
            "name": "Carrefour Pakistan",
            "retailer_type": "hypermarket",
            "website_url": "https://www.carrefour.pk/mafpak/en",
            "access_policy_status": "class_e_restricted_manual",
            "verification_status": "candidate_not_integrated",
        },
    ]

    for r_data in retailers_spec:
        existing = db.get(Retailer, r_data["id"]) or db.scalar(
            select(Retailer).where(Retailer.name == r_data["name"])
        )
        if not existing:
            db.add(Retailer(**r_data))
            created_retailers += 1
        else:
            existing.access_policy_status = r_data["access_policy_status"]
            existing.verification_status = r_data["verification_status"]
            existing.website_url = r_data["website_url"]
    db.flush()

    lahore = db.get(City, "lahore")
    if lahore:
        stores_spec = [
            {
                "retailer_id": "retailer_avenzo",
                "city_id": "lahore",
                "branch_name": "Avenzo Lahore Delivery",
                "public_address": "Lahore delivery service (DHA Phase 6, Phase 8 & across Lahore)",
                "delivery_coverage": "Lahore-wide; free in DHA Phase 6/8 & within 5km, or Lahore orders PKR 3,000+",
                "official_branch_reference": "https://www.getavenzo.com/help/qa",
                "delivery_fee_minor": None,  # Checkout-dependent outside free zones; never invent 0
                "free_delivery_threshold_minor": 300000,  # PKR 3,000 verified on /about & /help/qa
                "location_verification_status": "online_delivery_verified",
                "verification_source_id": "retailer_avenzo",
            },
            {
                "retailer_id": "retailer_metro",
                "city_id": "lahore",
                "branch_name": "METRO Airport Store",
                "public_address": "Lahore (verified via metro.pk/stores)",
                "official_branch_reference": "https://www.metro.pk/stores",
                "location_verification_status": "physical_branch_verified",
            },
            {
                "retailer_id": "retailer_metro",
                "city_id": "lahore",
                "branch_name": "METRO Model Town Store",
                "public_address": "Lahore (verified via metro.pk/stores)",
                "official_branch_reference": "https://www.metro.pk/stores",
                "location_verification_status": "physical_branch_verified",
            },
            {
                "retailer_id": "retailer_metro",
                "city_id": "lahore",
                "branch_name": "METRO Thokar Store",
                "public_address": "Lahore (verified via metro.pk/stores)",
                "official_branch_reference": "https://www.metro.pk/stores",
                "location_verification_status": "physical_branch_verified",
            },
            {
                "retailer_id": "retailer_metro",
                "city_id": "lahore",
                "branch_name": "METRO Ravi Store",
                "public_address": "Lahore (verified via metro.pk/stores)",
                "official_branch_reference": "https://www.metro.pk/stores",
                "location_verification_status": "physical_branch_verified",
            },
        ]
        for s_data in stores_spec:
            existing_s = db.scalar(
                select(Store).where(
                    Store.retailer_id == s_data["retailer_id"],
                    Store.city_id == s_data["city_id"],
                    Store.branch_name == s_data["branch_name"],
                )
            )
            if not existing_s:
                db.add(Store(**s_data, last_verified_at=utcnow()))
                created_stores += 1

    db.commit()
    return {
        "retailers_created": created_retailers,
        "stores_created": created_stores,
        "data_sources_created": created_sources,
    }
