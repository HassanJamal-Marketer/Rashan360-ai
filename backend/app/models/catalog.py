"""Location, retailer, and product catalog ORM models."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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


class City(Base):
    __tablename__ = "cities"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    name_urdu: Mapped[str | None] = mapped_column(String(120), nullable=True)
    province: Mapped[str] = mapped_column(String(80), nullable=False)
    country: Mapped[str] = mapped_column(String(64), nullable=False, default="Pakistan")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Karachi")
    pbs_city_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="provisional")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Retailer(Base):
    __tablename__ = "retailers"
    __table_args__ = (
        CheckConstraint(
            "retailer_type IN ('supermarket','hypermarket','kiryana','wholesale','online_store','other')",
            name="ck_retailers_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    retailer_type: Mapped[str] = mapped_column(String(32), nullable=False)
    website_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    access_policy_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unaudited")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="candidate")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    retailer_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    city_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_name: Mapped[str] = mapped_column(String(160), nullable=False)
    public_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    optional_latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    optional_longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    delivery_coverage: Mapped[str | None] = mapped_column(String(160), nullable=True)
    official_branch_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_fee_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    minimum_order_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    free_delivery_threshold_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    location_verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified"
    )
    verification_source_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PrivateShopLabel(Base):
    __tablename__ = "private_shop_labels"
    __table_args__ = (
        UniqueConstraint("household_id", "normalized_label", name="uq_private_shop_household_label"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    city_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="SET NULL"), nullable=True
    )
    shop_label: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_label: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    neighborhood: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ProductCategory(Base):
    __tablename__ = "product_categories"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    name_urdu: Mapped[str | None] = mapped_column(String(120), nullable=True)
    parent_category_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("product_categories.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class CanonicalProduct(Base):
    __tablename__ = "canonical_products"
    __table_args__ = (
        CheckConstraint("base_unit IN ('kg','L','unit')", name="ck_canonical_products_base_unit"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    category_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("product_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    canonical_name: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    name_urdu: Mapped[str | None] = mapped_column(String(180), nullable=True)
    product_type: Mapped[str] = mapped_column(String(80), nullable=False)
    specification: Mapped[str | None] = mapped_column(String(160), nullable=True)
    grade: Mapped[str | None] = mapped_column(String(80), nullable=True)
    base_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="provisional")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    canonical_name: Mapped[str] = mapped_column(String(140), unique=True, nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(140), unique=True, nullable=False, index=True)


class ProductVariant(Base):
    __tablename__ = "product_variants"
    __table_args__ = (
        CheckConstraint("package_quantity > 0", name="ck_variants_pkg_qty_pos"),
        CheckConstraint("normalized_quantity > 0", name="ck_variants_norm_qty_pos"),
        CheckConstraint("normalized_unit IN ('kg','L','unit')", name="ck_variants_norm_unit"),
        UniqueConstraint(
            "canonical_product_id",
            "brand_id",
            "variant_name",
            "package_quantity",
            "package_unit",
            name="uq_product_variant_identity",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    canonical_product_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    brand_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("brands.id", ondelete="SET NULL"), nullable=True, index=True
    )
    variant_name: Mapped[str] = mapped_column(String(200), nullable=False)
    package_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    package_unit: Mapped[str] = mapped_column(String(24), nullable=False)
    normalized_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    normalized_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    specification: Mapped[str | None] = mapped_column(String(160), nullable=True)
    grade: Mapped[str | None] = mapped_column(String(80), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="provisional")


class ProductAlias(Base):
    __tablename__ = "product_aliases"
    __table_args__ = (
        UniqueConstraint("canonical_product_id", "normalized_alias", name="uq_product_alias_norm"),
        Index("ix_product_aliases_norm_lang", "normalized_alias", "language"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    canonical_product_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    optional_product_variant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    alias: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(24), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="seed")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="provisional")
