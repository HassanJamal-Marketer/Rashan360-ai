"""Price provenance, ingestion audit, and official notification rule ORM models."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import new_uuid, utcnow

PRICE_KINDS = (
    "PBS_MINIMUM",
    "PBS_AVERAGE",
    "PBS_MAXIMUM",
    "NOTIFIED_MAXIMUM",
    "RETAILER_ADVERTISED",
    "USER_REPORTED_QUOTATION",
    "USER_CONFIRMED_RECEIPT",
    "DEMO_PRICE",
)


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False)
    official_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    access_method: Mapped[str] = mapped_column(String(48), nullable=False, default="manual_import")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="candidate")
    access_policy_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    freshness_policy: Mapped[str] = mapped_column(String(64), nullable=False, default="weekly")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class SourceDocument(Base):
    __tablename__ = "source_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    data_source_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    document_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    document_title: Mapped[str] = mapped_column(String(255), nullable=False)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    content_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    parser_version: Mapped[str] = mapped_column(String(32), nullable=False, default="0.1.0")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('started','completed','failed','partial')",
            name="ck_ingestion_runs_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    data_source_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_document_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("source_documents.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="started")
    records_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_rejected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)


class PriceObservation(Base):
    __tablename__ = "price_observations"
    __table_args__ = (
        CheckConstraint("amount_minor >= 0", name="ck_price_obs_amount_nonneg"),
        CheckConstraint("original_package_quantity > 0", name="ck_price_obs_orig_qty_pos"),
        CheckConstraint("normalized_quantity > 0", name="ck_price_obs_norm_qty_pos"),
        CheckConstraint("normalized_unit IN ('kg','L','unit')", name="ck_price_obs_norm_unit"),
        CheckConstraint(
            "price_kind IN ('PBS_MINIMUM','PBS_AVERAGE','PBS_MAXIMUM','NOTIFIED_MAXIMUM',"
            "'RETAILER_ADVERTISED','USER_REPORTED_QUOTATION','USER_CONFIRMED_RECEIPT','DEMO_PRICE')",
            name="ck_price_obs_kind",
        ),
        CheckConstraint(
            "availability_status IN ('available','unavailable','unknown')",
            name="ck_price_obs_avail",
        ),
        CheckConstraint(
            "location_scope IN ('BRANCH_VERIFIED','CITY_VERIFIED','DELIVERY_AREA_VERIFIED','NATIONAL_ONLINE','LOCATION_UNKNOWN')",
            name="ck_price_obs_location_scope",
        ),
        CheckConstraint("package_count >= 1", name="ck_price_obs_pkg_count_pos"),
        UniqueConstraint("dedup_key", name="uq_price_obs_dedup_key"),
        Index("ix_price_obs_prod_city_date", "canonical_product_id", "city_id", "observation_date"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    canonical_product_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    optional_product_variant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    city_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    optional_store_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    optional_private_shop_label_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("private_shop_labels.id", ondelete="SET NULL"), nullable=True
    )
    optional_household_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=True, index=True
    )
    data_source_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_document_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("source_documents.id", ondelete="SET NULL"), nullable=True
    )
    source_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    price_kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="PKR")
    original_package_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    original_package_unit: Mapped[str] = mapped_column(String(24), nullable=False)
    normalized_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    normalized_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    normalized_unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    observation_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    validity_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    validity_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    availability_status: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
    match_classification: Mapped[str] = mapped_column(String(32), nullable=False, default="POSSIBLE_MATCH")
    location_scope: Mapped[str] = mapped_column(
        String(32), nullable=False, default="CITY_VERIFIED", index=True
    )
    retailer_product_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    original_product_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    brand_name: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    product_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    regular_amount_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    promo_amount_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    offer_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    minimum_quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    is_membership_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_coupon_dependent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    package_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    dedup_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class NotifiedPriceRule(Base):
    __tablename__ = "notified_price_rules"
    __table_args__ = (
        CheckConstraint("maximum_price_minor >= 0", name="ck_notified_max_nonneg"),
        CheckConstraint("package_quantity > 0", name="ck_notified_pkg_qty_pos"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    source_document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("source_documents.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    canonical_product_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    jurisdiction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    province: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    optional_city_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    applicable_product_grade: Mapped[str | None] = mapped_column(String(80), nullable=True)
    applicable_specification: Mapped[str | None] = mapped_column(String(160), nullable=True)
    applicable_retail_context: Mapped[str | None] = mapped_column(String(120), nullable=True)
    maximum_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    package_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    package_unit: Mapped[str] = mapped_column(String(24), nullable=False)
    effective_start: Mapped[date] = mapped_column(Date, nullable=False)
    effective_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
