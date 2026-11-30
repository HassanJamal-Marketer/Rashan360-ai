"""Phase 5 retailer metadata, price location scope/offers, and Kiryana quotation workflow fields.

Revision ID: b501_phase5_retailers_quotations
Revises: a305b0b34115
Create Date: 2026-11-30 22:42:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b501_phase5_retailers_quotations"
down_revision = "a305b0b34115"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. stores: branch reference, delivery/fee fields, last verified timestamp
    with op.batch_alter_table("stores") as batch_op:
        batch_op.add_column(sa.Column("official_branch_reference", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("delivery_fee_minor", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("minimum_order_minor", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("free_delivery_threshold_minor", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True))

    # 2. price_observations: location scope, retailer SKU/name/brand/URL, promotional offer metadata
    with op.batch_alter_table("price_observations") as batch_op:
        batch_op.add_column(
            sa.Column(
                "location_scope",
                sa.String(length=32),
                nullable=False,
                server_default="CITY_VERIFIED",
            )
        )
        batch_op.add_column(sa.Column("retailer_product_id", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("original_product_name", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("brand_name", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("product_url", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("regular_amount_minor", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("promo_amount_minor", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("offer_conditions", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("minimum_quantity", sa.Numeric(12, 4), nullable=True))
        batch_op.add_column(
            sa.Column(
                "is_membership_only",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "is_coupon_dependent",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "package_count",
                sa.Integer(),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.create_index("ix_price_observations_location_scope", ["location_scope"])
        batch_op.create_index("ix_price_observations_retailer_product_id", ["retailer_product_id"])
        batch_op.create_index("ix_price_observations_brand_name", ["brand_name"])

    # 3. quotations: confirmation timestamp, notes, updated_at
    with op.batch_alter_table("quotations") as batch_op:
        batch_op.add_column(sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("notes", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    # 4. quotation_items: brand, price basis, normalized qty/unit, clarification fields
    with op.batch_alter_table("quotation_items") as batch_op:
        batch_op.add_column(sa.Column("brand_name", sa.String(length=120), nullable=True))
        batch_op.add_column(
            sa.Column(
                "price_basis",
                sa.String(length=24),
                nullable=False,
                server_default="TOTAL_FOR_QUANTITY",
            )
        )
        batch_op.add_column(sa.Column("normalized_quantity", sa.Numeric(12, 4), nullable=True))
        batch_op.add_column(sa.Column("normalized_unit", sa.String(length=16), nullable=True))
        batch_op.add_column(
            sa.Column(
                "needs_clarification",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(sa.Column("clarification_reason", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("notes", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("quotation_items") as batch_op:
        batch_op.drop_column("notes")
        batch_op.drop_column("clarification_reason")
        batch_op.drop_column("needs_clarification")
        batch_op.drop_column("normalized_unit")
        batch_op.drop_column("normalized_quantity")
        batch_op.drop_column("price_basis")
        batch_op.drop_column("brand_name")

    with op.batch_alter_table("quotations") as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("notes")
        batch_op.drop_column("confirmed_at")

    with op.batch_alter_table("price_observations") as batch_op:
        batch_op.drop_index("ix_price_observations_brand_name")
        batch_op.drop_index("ix_price_observations_retailer_product_id")
        batch_op.drop_index("ix_price_observations_location_scope")
        batch_op.drop_column("package_count")
        batch_op.drop_column("is_coupon_dependent")
        batch_op.drop_column("is_membership_only")
        batch_op.drop_column("minimum_quantity")
        batch_op.drop_column("offer_conditions")
        batch_op.drop_column("promo_amount_minor")
        batch_op.drop_column("regular_amount_minor")
        batch_op.drop_column("product_url")
        batch_op.drop_column("brand_name")
        batch_op.drop_column("original_product_name")
        batch_op.drop_column("retailer_product_id")
        batch_op.drop_column("location_scope")

    with op.batch_alter_table("stores") as batch_op:
        batch_op.drop_column("last_verified_at")
        batch_op.drop_column("free_delivery_threshold_minor")
        batch_op.drop_column("minimum_order_minor")
        batch_op.drop_column("delivery_fee_minor")
        batch_op.drop_column("official_branch_reference")
