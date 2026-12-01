"""Phase 11 personal grocery baskets and immutable basket versioning.

Revision ID: b1101_phase11_analytics
Revises: b1001_phase10_adaptive
Create Date: 2026-12-01
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b1101_phase11_analytics"
down_revision = "b1001_phase10_adaptive"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "personal_baskets",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column(
            "city_id",
            sa.String(64),
            sa.ForeignKey("cities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("price_source_type", sa.String(48), nullable=False, server_default="pbs_spi"),
        sa.Column("price_kind", sa.String(32), nullable=False, server_default="PBS_AVERAGE"),
        sa.Column("active_version_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_personal_baskets_household_id", "personal_baskets", ["household_id"])
    op.create_index("ix_personal_baskets_city_id", "personal_baskets", ["city_id"])

    op.create_table(
        "personal_basket_versions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "basket_id",
            sa.String(64),
            sa.ForeignKey("personal_baskets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("baseline_date", sa.Date(), nullable=False),
        sa.Column(
            "city_id",
            sa.String(64),
            sa.ForeignKey("cities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("price_source_type", sa.String(48), nullable=False, server_default="pbs_spi"),
        sa.Column("price_kind", sa.String(32), nullable=False, server_default="PBS_AVERAGE"),
        sa.Column("change_note", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("basket_id", "version_number", name="uq_personal_basket_version_num"),
        sa.CheckConstraint("version_number >= 1", name="ck_personal_basket_ver_pos"),
        sa.CheckConstraint(
            "price_kind IN ('PBS_MINIMUM','PBS_AVERAGE','PBS_MAXIMUM','RETAILER_ADVERTISED','USER_REPORTED_QUOTATION','USER_CONFIRMED_RECEIPT','NOTIFIED_MAXIMUM')",
            name="ck_personal_basket_ver_price_kind",
        ),
    )
    op.create_index("ix_personal_basket_versions_basket_id", "personal_basket_versions", ["basket_id"])

    op.create_table(
        "personal_basket_items",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "basket_version_id",
            sa.String(64),
            sa.ForeignKey("personal_basket_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "canonical_product_id",
            sa.String(64),
            sa.ForeignKey("canonical_products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("specification", sa.String(160), nullable=True),
        sa.Column("fixed_quantity", sa.Numeric(12, 4), nullable=False),
        sa.Column("normalized_unit", sa.String(24), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("fixed_quantity > 0", name="ck_personal_basket_item_qty_pos"),
        sa.UniqueConstraint(
            "basket_version_id", "canonical_product_id", name="uq_personal_basket_item_prod"
        ),
    )
    op.create_index("ix_personal_basket_items_basket_version_id", "personal_basket_items", ["basket_version_id"])


def downgrade() -> None:
    op.drop_table("personal_basket_items")
    op.drop_table("personal_basket_versions")
    op.drop_table("personal_baskets")
