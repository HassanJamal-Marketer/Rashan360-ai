"""Phase 8 HaqCheck 2.0 receipt lifecycle, shelf price evidence, complaint drafts, and receipt events.

Revision ID: b801_phase8_haqcheck
Revises: b701_phase7_rashan_rescue
Create Date: 2026-12-01 13:05:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b801_phase8_haqcheck"
down_revision = "b701_phase7_rashan_rescue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend receipts with Phase 8 lifecycle, charges, branch/reference, and purchase link
    with op.batch_alter_table("receipts") as batch_op:
        batch_op.add_column(sa.Column("merchant_branch", sa.String(160), nullable=True))
        batch_op.add_column(sa.Column("receipt_reference", sa.String(120), nullable=True))
        batch_op.add_column(
            sa.Column("additional_charges_minor", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(sa.Column("payment_amount_minor", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("change_amount_minor", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("document_type", sa.String(32), nullable=False, server_default="manual")
        )
        batch_op.add_column(
            sa.Column("tax_basis", sa.String(24), nullable=False, server_default="exclusive")
        )
        batch_op.add_column(
            sa.Column("lifecycle_status", sa.String(24), nullable=False, server_default="DRAFT")
        )
        batch_op.add_column(
            sa.Column("unreadable_fields_json", sa.Text(), nullable=False, server_default="[]")
        )
        batch_op.add_column(
            sa.Column("extraction_warnings_json", sa.Text(), nullable=False, server_default="[]")
        )
        batch_op.add_column(sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("linked_purchase_id", sa.String(64), nullable=True))
        batch_op.create_check_constraint(
            "ck_receipts_add_charges_nonneg", "additional_charges_minor >= 0"
        )
        batch_op.create_index("ix_receipts_linked_purchase_id", ["linked_purchase_id"])

    # 2. Extend receipt_items with package metadata, price_basis, grocery flag, review flags
    with op.batch_alter_table("receipt_items") as batch_op:
        batch_op.add_column(sa.Column("line_number", sa.Integer(), nullable=False, server_default="1"))
        batch_op.add_column(sa.Column("brand_name", sa.String(120), nullable=True))
        batch_op.add_column(sa.Column("package_quantity", sa.Numeric(12, 4), nullable=True))
        batch_op.add_column(sa.Column("package_unit", sa.String(24), nullable=True))
        batch_op.add_column(
            sa.Column(
                "price_basis",
                sa.String(32),
                nullable=False,
                server_default="UNIT_PRICE_AND_TOTAL",
            )
        )
        batch_op.add_column(
            sa.Column("is_grocery", sa.Boolean(), nullable=False, server_default=sa.text("1"))
        )
        batch_op.add_column(
            sa.Column("review_required", sa.Boolean(), nullable=False, server_default=sa.text("0"))
        )
        batch_op.add_column(
            sa.Column("unreadable_fields_json", sa.Text(), nullable=False, server_default="[]")
        )

    # 3. Extend receipt_audits with structured report snapshot JSON
    with op.batch_alter_table("receipt_audits") as batch_op:
        batch_op.add_column(sa.Column("report_json", sa.Text(), nullable=False, server_default="{}"))

    # 4. Create shelf_price_evidences
    op.create_table(
        "shelf_price_evidences",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "receipt_id",
            sa.String(64),
            sa.ForeignKey("receipts.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "receipt_item_id",
            sa.String(64),
            sa.ForeignKey("receipt_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("store_label", sa.String(160), nullable=False),
        sa.Column("merchant_branch", sa.String(160), nullable=True),
        sa.Column("observation_date", sa.Date(), nullable=False),
        sa.Column("product_name", sa.String(200), nullable=False),
        sa.Column("brand_name", sa.String(120), nullable=True),
        sa.Column("product_variant", sa.String(160), nullable=True),
        sa.Column("barcode", sa.String(64), nullable=True),
        sa.Column("package_quantity", sa.Numeric(12, 4), nullable=True),
        sa.Column("package_unit", sa.String(24), nullable=True),
        sa.Column("displayed_price_minor", sa.Integer(), nullable=False),
        sa.Column("regular_price_minor", sa.Integer(), nullable=True),
        sa.Column("promotional_price_minor", sa.Integer(), nullable=True),
        sa.Column("offer_conditions", sa.Text(), nullable=True),
        sa.Column("membership_required", sa.Boolean(), nullable=True),
        sa.Column("quantity_restriction", sa.String(120), nullable=True),
        sa.Column("offer_valid_from", sa.Date(), nullable=True),
        sa.Column("offer_valid_until", sa.Date(), nullable=True),
        sa.Column(
            "compatibility_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column("comparison_result_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    # 5. Create complaint_drafts
    op.create_table(
        "complaint_drafts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "receipt_id",
            sa.String(64),
            sa.ForeignKey("receipts.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "receipt_audit_id",
            sa.String(64),
            sa.ForeignKey("receipt_audits.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("merchant_name", sa.String(160), nullable=False),
        sa.Column("merchant_branch", sa.String(160), nullable=True),
        sa.Column("purchase_date", sa.Date(), nullable=False),
        sa.Column("language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("draft_title", sa.String(200), nullable=False),
        sa.Column("draft_body", sa.Text(), nullable=False),
        sa.Column("evidence_summary_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("submission_status", sa.String(24), nullable=False, server_default="draft_only"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    # 6. Extend household_events check constraint with Phase 8 receipt event types
    with op.batch_alter_table("household_events") as batch_op:
        batch_op.drop_constraint("ck_household_events_type", type_="check")
        batch_op.create_check_constraint(
            "ck_household_events_type",
            "event_type IN ('BUDGET_CREATED','BUDGET_ADJUSTED','PURCHASE_CONFIRMED',"
            "'PANTRY_UPDATED','REQUIREMENT_UPDATED','PRICE_SNAPSHOT_IMPORTED',"
            "'PLAN_APPROVED','PLAN_REVIEW_REQUESTED',"
            "'RETAIL_PRICE_SNAPSHOT_IMPORTED','QUOTATION_CONFIRMED','QUOTATION_UPDATED','QUOTATION_EXPIRED',"
            "'RECEIPT_CONFIRMED','RECEIPT_AUDITED','RECEIPT_LINKED_TO_PURCHASE')",
        )


def downgrade() -> None:
    with op.batch_alter_table("household_events") as batch_op:
        batch_op.drop_constraint("ck_household_events_type", type_="check")
        batch_op.create_check_constraint(
            "ck_household_events_type",
            "event_type IN ('BUDGET_CREATED','BUDGET_ADJUSTED','PURCHASE_CONFIRMED',"
            "'PANTRY_UPDATED','REQUIREMENT_UPDATED','PRICE_SNAPSHOT_IMPORTED',"
            "'PLAN_APPROVED','PLAN_REVIEW_REQUESTED',"
            "'RETAIL_PRICE_SNAPSHOT_IMPORTED','QUOTATION_CONFIRMED','QUOTATION_UPDATED','QUOTATION_EXPIRED')",
        )

    op.drop_table("complaint_drafts")
    op.drop_table("shelf_price_evidences")

    with op.batch_alter_table("receipt_audits") as batch_op:
        batch_op.drop_column("report_json")

    with op.batch_alter_table("receipt_items") as batch_op:
        batch_op.drop_column("unreadable_fields_json")
        batch_op.drop_column("review_required")
        batch_op.drop_column("is_grocery")
        batch_op.drop_column("price_basis")
        batch_op.drop_column("package_unit")
        batch_op.drop_column("package_quantity")
        batch_op.drop_column("brand_name")
        batch_op.drop_column("line_number")

    with op.batch_alter_table("receipts") as batch_op:
        batch_op.drop_index("ix_receipts_linked_purchase_id")
        batch_op.drop_constraint("ck_receipts_add_charges_nonneg", type_="check")
        batch_op.drop_column("linked_purchase_id")
        batch_op.drop_column("confirmed_at")
        batch_op.drop_column("extraction_warnings_json")
        batch_op.drop_column("unreadable_fields_json")
        batch_op.drop_column("lifecycle_status")
        batch_op.drop_column("tax_basis")
        batch_op.drop_column("document_type")
        batch_op.drop_column("change_amount_minor")
        batch_op.drop_column("payment_amount_minor")
        batch_op.drop_column("additional_charges_minor")
        batch_op.drop_column("receipt_reference")
        batch_op.drop_column("merchant_branch")
