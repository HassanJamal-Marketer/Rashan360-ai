"""Strict Pydantic v2 structured-output schemas for Gemini multimodal extraction.

Rules enforced:
- extra="forbid" to reject unexpected hallucinated keys.
- Exact decimal strings for money/quantities; reject NaN, Infinity, malformed numbers, and negatives.
- Null for unreadable/unknown values; never fabricate missing data.
- Explicit review_required flags instead of uncalibrated confidence scores.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SUPPORTED_CURRENCIES = {"PKR"}


def _validate_nonneg_decimal_str(value: str | int | float | None, *, field_name: str) -> str | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal value for {field_name}: '{value}'") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite numeric value for {field_name} is not allowed.")
    if dec < 0:
        raise ValueError(f"Negative value for {field_name} is not allowed.")
    return format(dec.normalize(), "f") if dec != 0 else "0"


class ExtractedReceiptItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_number: int = Field(..., ge=1, le=500)
    original_product_text: str = Field(..., min_length=1, max_length=240)
    product_name_candidate: str | None = Field(default=None, max_length=200)
    brand_candidate: str | None = Field(default=None, max_length=120)
    package_quantity: str | None = Field(default=None)
    package_unit: str | None = Field(default=None, max_length=32)
    purchase_quantity: str | None = Field(default=None)
    purchase_unit: str | None = Field(default=None, max_length=32)
    unit_price: str | None = Field(default=None)
    printed_line_total: str | None = Field(default=None)
    line_discount: str | None = Field(default=None)
    line_tax: str | None = Field(default=None)
    price_basis: Literal[
        "UNIT_PRICE_AND_TOTAL",
        "TOTAL_FOR_QUANTITY",
        "PRICE_PER_UNIT",
        "AMBIGUOUS",
        "UNKNOWN",
    ] = "UNKNOWN"
    unreadable_fields: list[str] = Field(default_factory=list)
    review_required: bool = True

    @field_validator(
        "package_quantity",
        "purchase_quantity",
        "unit_price",
        "printed_line_total",
        "line_discount",
        "line_tax",
        mode="before",
    )
    @classmethod
    def _check_decimal(cls, v: object, info) -> str | None:
        return _validate_nonneg_decimal_str(v, field_name=info.field_name)


class ExtractedReceiptDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: Literal["printed_receipt", "handwritten_receipt", "unknown"] = "unknown"
    merchant_name: str | None = Field(default=None, max_length=160)
    merchant_branch: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=80)
    receipt_date: str | None = Field(default=None, max_length=32)
    receipt_reference: str | None = Field(default=None, max_length=120)
    currency: str | None = Field(default="PKR", max_length=8)
    items: list[ExtractedReceiptItem] = Field(default_factory=list, max_length=100)
    printed_subtotal: str | None = Field(default=None)
    printed_discount: str | None = Field(default=None)
    printed_tax: str | None = Field(default=None)
    printed_additional_charges: str | None = Field(default=None)
    printed_grand_total: str | None = Field(default=None)
    payment_amount: str | None = Field(default=None)
    change_amount: str | None = Field(default=None)
    unreadable_fields: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)

    @field_validator("currency", mode="before")
    @classmethod
    def _check_currency(cls, v: object) -> str | None:
        if v is None:
            return None
        c = str(v).strip().upper()
        if not c:
            return None
        if c in {"RS", "RS.", "PKR", "RUPEES", "₨"}:
            return "PKR"
        if c not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Unsupported currency '{c}'. Only PKR is supported.")
        return c

    @field_validator(
        "printed_subtotal",
        "printed_discount",
        "printed_tax",
        "printed_additional_charges",
        "printed_grand_total",
        "payment_amount",
        "change_amount",
        mode="before",
    )
    @classmethod
    def _check_money(cls, v: object, info) -> str | None:
        return _validate_nonneg_decimal_str(v, field_name=info.field_name)


class ExtractedShelfLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_name: str | None = Field(default=None, max_length=200)
    brand: str | None = Field(default=None, max_length=120)
    product_variant: str | None = Field(default=None, max_length=160)
    barcode: str | None = Field(default=None, max_length=64)
    package_quantity: str | None = Field(default=None)
    package_unit: str | None = Field(default=None, max_length=32)
    displayed_price: str | None = Field(default=None)
    regular_price: str | None = Field(default=None)
    promotional_price: str | None = Field(default=None)
    currency: str | None = Field(default="PKR", max_length=8)
    offer_conditions: str | None = Field(default=None, max_length=300)
    membership_required: bool | None = None
    quantity_restriction: str | None = Field(default=None, max_length=120)
    offer_valid_from: str | None = Field(default=None, max_length=32)
    offer_valid_until: str | None = Field(default=None, max_length=32)
    store_name_visible: str | None = Field(default=None, max_length=160)
    unreadable_fields: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    review_required: bool = True

    @field_validator(
        "package_quantity",
        "displayed_price",
        "regular_price",
        "promotional_price",
        mode="before",
    )
    @classmethod
    def _check_money_qty(cls, v: object, info) -> str | None:
        return _validate_nonneg_decimal_str(v, field_name=info.field_name)

    @field_validator("currency", mode="before")
    @classmethod
    def _check_currency(cls, v: object) -> str | None:
        if v is None:
            return None
        c = str(v).strip().upper()
        if not c:
            return None
        if c in {"RS", "RS.", "PKR", "RUPEES", "₨"}:
            return "PKR"
        if c not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Unsupported currency '{c}'. Only PKR is supported.")
        return c


class ExtractedQuotationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_number: int = Field(..., ge=1, le=500)
    original_product_text: str = Field(..., min_length=1, max_length=240)
    product_name_candidate: str | None = Field(default=None, max_length=200)
    brand_candidate: str | None = Field(default=None, max_length=120)
    package_quantity: str | None = Field(default=None)
    package_unit: str | None = Field(default=None, max_length=32)
    quoted_price: str | None = Field(default=None)
    price_basis: Literal["TOTAL_FOR_QUANTITY", "PRICE_PER_UNIT", "UNKNOWN"] = "UNKNOWN"
    offer_conditions: str | None = Field(default=None, max_length=240)
    unreadable_fields: list[str] = Field(default_factory=list)
    review_required: bool = True

    @field_validator("package_quantity", "quoted_price", mode="before")
    @classmethod
    def _check_decimal(cls, v: object, info) -> str | None:
        return _validate_nonneg_decimal_str(v, field_name=info.field_name)


class ExtractedQuotationDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_kind: Literal[
        "handwritten_quotation",
        "shop_price_board",
        "whatsapp_quotation",
        "other",
    ] = "handwritten_quotation"
    shop_name: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=80)
    quotation_date: str | None = Field(default=None, max_length=32)
    validity_end: str | None = Field(default=None, max_length=32)
    currency: str | None = Field(default="PKR", max_length=8)
    items: list[ExtractedQuotationItem] = Field(default_factory=list, max_length=100)
    unreadable_fields: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)

    @field_validator("currency", mode="before")
    @classmethod
    def _check_currency(cls, v: object) -> str | None:
        if v is None:
            return None
        c = str(v).strip().upper()
        if not c:
            return None
        if c in {"RS", "RS.", "PKR", "RUPEES", "₨"}:
            return "PKR"
        if c not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Unsupported currency '{c}'. Only PKR is supported.")
        return c
