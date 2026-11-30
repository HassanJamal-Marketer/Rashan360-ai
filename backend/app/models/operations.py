"""Pantry, grocery requirements, Kiryana quotations, receipts, and audit ORM models."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import new_uuid, utcnow


class PantryItem(Base):
    __tablename__ = "pantry_items"
    __table_args__ = (
        CheckConstraint("available_quantity >= 0", name="ck_pantry_avail_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_product_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="SET NULL"), nullable=True
    )
    optional_product_variant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    original_product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    available_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    normalized_quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    normalized_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    optional_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class GroceryRequirement(Base):
    __tablename__ = "grocery_requirements"
    __table_args__ = (
        CheckConstraint("required_quantity > 0", name="ck_req_qty_pos"),
        CheckConstraint("priority IN ('essential','optional')", name="ck_req_priority"),
        CheckConstraint(
            "confirmation_status IN ('pending','confirmed')",
            name="ck_req_confirm_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    budget_cycle_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("budget_cycles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    canonical_product_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="SET NULL"), nullable=True
    )
    optional_product_variant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    original_product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    required_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="optional")
    preferred_brand_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("brands.id", ondelete="SET NULL"), nullable=True
    )
    substitution_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confirmation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="confirmed")


class SubstitutionPreference(Base):
    __tablename__ = "substitution_preferences"
    __table_args__ = (
        CheckConstraint(
            "approval_status IN ('pending','approved','rejected')",
            name="ck_sub_pref_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_product_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="RESTRICT"), nullable=False
    )
    alternative_product_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="RESTRICT"), nullable=False
    )
    approval_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Quotation(Base):
    __tablename__ = "quotations"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('manual_entry','shop_price_board','handwritten_quotation','whatsapp_quotation','other')",
            name="ck_quotations_source_type",
        ),
        CheckConstraint(
            "sharing_consent_status IN ('private','opted_in_anonymized')",
            name="ck_quotations_sharing",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    private_shop_label_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("private_shop_labels.id", ondelete="RESTRICT"), nullable=False
    )
    optional_store_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    city_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False
    )
    quotation_date: Mapped[date] = mapped_column(Date, nullable=False)
    validity_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="manual_entry")
    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    sharing_consent_status: Mapped[str] = mapped_column(String(32), nullable=False, default="private")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class QuotationItem(Base):
    __tablename__ = "quotation_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_quot_item_qty_pos"),
        CheckConstraint("quoted_price_minor >= 0", name="ck_quot_item_price_nonneg"),
        CheckConstraint(
            "price_basis IN ('TOTAL_FOR_QUANTITY','PRICE_PER_UNIT','UNKNOWN')",
            name="ck_quot_item_price_basis",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    quotation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    canonical_product_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="SET NULL"), nullable=True
    )
    optional_product_variant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    quoted_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    price_basis: Mapped[str] = mapped_column(
        String(24), nullable=False, default="TOTAL_FOR_QUANTITY"
    )
    normalized_quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    normalized_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    normalized_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    match_classification: Mapped[str] = mapped_column(String(32), nullable=False, default="UNMATCHED")
    needs_clarification: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    clarification_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = (
        CheckConstraint("subtotal_minor >= 0", name="ck_receipts_subtotal_nonneg"),
        CheckConstraint("discount_total_minor >= 0", name="ck_receipts_disc_nonneg"),
        CheckConstraint("tax_total_minor >= 0", name="ck_receipts_tax_nonneg"),
        CheckConstraint("grand_total_minor >= 0", name="ck_receipts_grand_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    optional_store_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    store_label: Mapped[str] = mapped_column(String(160), nullable=False)
    city_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False
    )
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="PKR")
    subtotal_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discount_total_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tax_total_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    grand_total_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extraction_status: Mapped[str] = mapped_column(String(24), nullable=False, default="manual")
    confirmation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="confirmed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ReceiptItem(Base):
    __tablename__ = "receipt_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_rec_item_qty_pos"),
        CheckConstraint("unit_price_minor >= 0", name="ck_rec_item_unit_nonneg"),
        CheckConstraint("line_total_minor >= 0", name="ck_rec_item_line_nonneg"),
        CheckConstraint("discount_minor >= 0", name="ck_rec_item_disc_nonneg"),
        CheckConstraint("tax_minor >= 0", name="ck_rec_item_tax_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    receipt_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("receipts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    canonical_product_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="SET NULL"), nullable=True
    )
    optional_product_variant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    unit_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tax_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    match_classification: Mapped[str] = mapped_column(String(32), nullable=False, default="UNMATCHED")
    confirmation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="confirmed")


class ReceiptEvidence(Base):
    __tablename__ = "receipt_evidence"
    __table_args__ = (
        CheckConstraint(
            "evidence_type IN ('receipt','shelf_label','promotional_offer','manual_entry')",
            name="ck_rec_evidence_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    receipt_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("receipts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_type: Mapped[str] = mapped_column(String(32), nullable=False)
    safe_metadata: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    user_confirmation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    retention_status: Mapped[str] = mapped_column(String(24), nullable=False, default="metadata_only")


class ReceiptAudit(Base):
    __tablename__ = "receipt_audits"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    receipt_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("receipts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    audit_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    audit_status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditFinding(Base):
    __tablename__ = "audit_findings"
    __table_args__ = (
        CheckConstraint(
            "audit_layer IN ('billing_accuracy','shelf_checkout_comparison','official_price_compliance')",
            name="ck_audit_finding_layer",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    receipt_audit_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("receipt_audits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    optional_receipt_item_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("receipt_items.id", ondelete="SET NULL"), nullable=True
    )
    audit_layer: Mapped[str] = mapped_column(String(40), nullable=False)
    finding_type: Mapped[str] = mapped_column(String(64), nullable=False)
    observed_amount_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reference_amount_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    difference_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_observation_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("price_observations.id", ondelete="SET NULL"), nullable=True
    )
    evidence_status: Mapped[str] = mapped_column(String(32), nullable=False, default="verified_arithmetic")
    user_review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
