"""Phase 11 Personal Grocery Basket & Immutable Versioning ORM models."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import new_uuid, utcnow


class PersonalBasket(Base):
    """Session-scoped household fixed grocery basket for personal inflation tracking."""

    __tablename__ = "personal_baskets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    city_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    price_source_type: Mapped[str] = mapped_column(String(48), nullable=False, default="pbs_spi")
    price_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="PBS_AVERAGE")
    active_version_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class PersonalBasketVersion(Base):
    """Immutable frozen snapshot of a personal basket's composition and baseline date."""

    __tablename__ = "personal_basket_versions"
    __table_args__ = (
        UniqueConstraint("basket_id", "version_number", name="uq_personal_basket_version_num"),
        CheckConstraint("version_number >= 1", name="ck_personal_basket_ver_pos"),
        CheckConstraint(
            "price_kind IN ('PBS_MINIMUM','PBS_AVERAGE','PBS_MAXIMUM','RETAILER_ADVERTISED','USER_REPORTED_QUOTATION','USER_CONFIRMED_RECEIPT','NOTIFIED_MAXIMUM')",
            name="ck_personal_basket_ver_price_kind",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    basket_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("personal_baskets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    baseline_date: Mapped[date] = mapped_column(Date, nullable=False)
    city_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False
    )
    price_source_type: Mapped[str] = mapped_column(String(48), nullable=False, default="pbs_spi")
    price_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="PBS_AVERAGE")
    change_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class PersonalBasketItem(Base):
    """Fixed-quantity commodity row belonging to an immutable PersonalBasketVersion."""

    __tablename__ = "personal_basket_items"
    __table_args__ = (
        CheckConstraint("fixed_quantity > 0", name="ck_personal_basket_item_qty_pos"),
        UniqueConstraint(
            "basket_version_id", "canonical_product_id", name="uq_personal_basket_item_prod"
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    basket_version_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("personal_basket_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_product_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="RESTRICT"), nullable=False
    )
    specification: Mapped[str | None] = mapped_column(String(160), nullable=True)
    fixed_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    normalized_unit: Mapped[str] = mapped_column(String(24), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
