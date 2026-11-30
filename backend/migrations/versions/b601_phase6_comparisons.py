"""Add Phase 6 basket_comparisons immutable snapshot table.

Revision ID: b601_phase6_comparisons
Revises: b502_phase5_event_types
Create Date: 2026-12-01 00:26:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b601_phase6_comparisons"
down_revision = "b502_phase5_event_types"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "basket_comparisons",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(length=64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "city_id",
            sa.String(length=64),
            sa.ForeignKey("cities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("request_snapshot_json", sa.Text(), nullable=False),
        sa.Column("price_snapshot_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("selected_strategy", sa.String(length=32), nullable=True),
        sa.Column("data_freshness", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_basket_comparisons_household_id", "basket_comparisons", ["household_id"])
    op.create_index("ix_basket_comparisons_city_id", "basket_comparisons", ["city_id"])


def downgrade() -> None:
    op.drop_index("ix_basket_comparisons_city_id", table_name="basket_comparisons")
    op.drop_index("ix_basket_comparisons_household_id", table_name="basket_comparisons")
    op.drop_table("basket_comparisons")
