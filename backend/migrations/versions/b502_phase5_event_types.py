"""Extend household_events check constraint with Phase 5 retail & quotation event types.

Revision ID: b502_phase5_event_types
Revises: b501_phase5_retailers_quotations
Create Date: 2026-11-30 22:57:00.000000
"""

from __future__ import annotations

from alembic import op

revision = "b502_phase5_event_types"
down_revision = "b501_phase5_retailers_quotations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("household_events") as batch_op:
        batch_op.drop_constraint("ck_household_events_type", type_="check")
        batch_op.create_check_constraint(
            "ck_household_events_type",
            "event_type IN ('BUDGET_CREATED','BUDGET_ADJUSTED','PURCHASE_CONFIRMED',"
            "'PANTRY_UPDATED','REQUIREMENT_UPDATED','PRICE_SNAPSHOT_IMPORTED',"
            "'PLAN_APPROVED','PLAN_REVIEW_REQUESTED',"
            "'RETAIL_PRICE_SNAPSHOT_IMPORTED','QUOTATION_CONFIRMED','QUOTATION_UPDATED','QUOTATION_EXPIRED')",
        )


def downgrade() -> None:
    with op.batch_alter_table("household_events") as batch_op:
        batch_op.drop_constraint("ck_household_events_type", type_="check")
        batch_op.create_check_constraint(
            "ck_household_events_type",
            "event_type IN ('BUDGET_CREATED','BUDGET_ADJUSTED','PURCHASE_CONFIRMED',"
            "'PANTRY_UPDATED','REQUIREMENT_UPDATED','PRICE_SNAPSHOT_IMPORTED',"
            "'PLAN_APPROVED','PLAN_REVIEW_REQUESTED')",
        )
