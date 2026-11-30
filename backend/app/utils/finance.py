"""Deterministic integer-paisa and Decimal financial calculations for Rashan360 AI."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    KARACHI_TZ = ZoneInfo("Asia/Karachi")
except ZoneInfoNotFoundError:
    KARACHI_TZ = timezone(timedelta(hours=5))
PAISA_FACTOR = Decimal("100")
UNIT_PRICE_QUANT = Decimal("0.0001")
PKR_QUANT = Decimal("0.01")


class FinancialValidationError(ValueError):
    """Raised when monetary or quantity inputs fail strict financial validation."""


def parse_decimal(value: Decimal | int | str, field_name: str = "value") -> Decimal:
    """Parse a strict finite Decimal (rejects NaN, Infinity, invalid strings)."""
    if isinstance(value, bool):
        raise FinancialValidationError(f"{field_name} cannot be a boolean.")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise FinancialValidationError(f"Invalid numeric value for {field_name}.") from exc

    if not dec.is_finite():
        raise FinancialValidationError(f"{field_name} must be finite (no NaN/Infinity).")
    return dec


def pkr_to_minor(
    value: Decimal | int | str,
    *,
    allow_negative: bool = False,
    field_name: str = "amount_pkr",
) -> int:
    """Convert a PKR decimal/string amount into exact integer paisa.

    Rejects values with more than 2 fractional digits to prevent silent precision loss.
    """
    dec = parse_decimal(value, field_name)
    if not allow_negative and dec < 0:
        raise FinancialValidationError(f"{field_name} cannot be negative.")

    # Reject precision finer than 2 decimal places (paisa)
    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        # Check if trailing digits beyond 2 decimals are non-zero
        if dec != dec.quantize(PKR_QUANT, rounding=ROUND_HALF_UP):
            raise FinancialValidationError(
                f"{field_name} has more than 2 decimal places (invalid PKR paisa precision)."
            )

    minor = (dec * PAISA_FACTOR).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(minor)


def minor_to_pkr_decimal(amount_minor: int) -> Decimal:
    """Convert integer paisa to an exact 2-decimal-place PKR Decimal."""
    return (Decimal(amount_minor) / PAISA_FACTOR).quantize(PKR_QUANT, rounding=ROUND_HALF_UP)


def minor_to_pkr_str(amount_minor: int) -> str:
    """Format integer paisa as an exact decimal string (e.g. '185.50')."""
    return f"{minor_to_pkr_decimal(amount_minor):.2f}"


def compute_normalized_unit_price(
    amount_minor: int,
    normalized_quantity: Decimal,
) -> Decimal:
    """Compute exact normalized unit price in PKR per canonical base unit.

    Example: 10000 paisa (PKR 100) / 0.5 kg = Decimal('200.0000').
    """
    if amount_minor < 0:
        raise FinancialValidationError("Price amount cannot be negative.")
    qty = parse_decimal(normalized_quantity, "normalized_quantity")
    if qty <= 0:
        raise FinancialValidationError("Package quantity must be greater than zero.")
    pkr_amount = Decimal(amount_minor) / PAISA_FACTOR
    return (pkr_amount / qty).quantize(UNIT_PRICE_QUANT, rounding=ROUND_HALF_UP)


def compute_remaining_budget_minor(
    allocated_budget_minor: int,
    confirmed_adjustments_minor: int,
    opening_spending_minor: int,
    confirmed_purchases_minor: int,
) -> int:
    """Derive remaining budget in paisa. Negative values represent a valid shortfall."""
    return (
        allocated_budget_minor
        + confirmed_adjustments_minor
        - opening_spending_minor
        - confirmed_purchases_minor
    )


def compute_daily_allowance_minor(
    remaining_minor: int,
    days_remaining: int,
) -> int | None:
    """Compute daily allowance in paisa using ROUND_HALF_UP; None if days <= 0."""
    if days_remaining <= 0:
        return None
    if remaining_minor <= 0:
        return 0
    daily = (Decimal(remaining_minor) / Decimal(days_remaining)).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    )
    return int(daily)


def karachi_today() -> date:
    """Return today's calendar date in Asia/Karachi timezone."""
    return datetime.now(KARACHI_TZ).date()
