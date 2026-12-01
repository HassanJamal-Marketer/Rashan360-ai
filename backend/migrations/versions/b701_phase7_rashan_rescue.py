"""Add Phase 7 Rashan Rescue plan version snapshot & reserve metadata columns.

Revision ID: b701_phase7_rashan_rescue
Revises: b601_phase6_comparisons
Create Date: 2026-12-01 01:25:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b701_phase7_rashan_rescue"
down_revision = "b601_phase6_comparisons"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("shopping_plan_versions") as batch_op:
        batch_op.add_column(
            sa.Column("protected_reserve_minor", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column(
                "affordability_status",
                sa.String(length=24),
                nullable=False,
                server_default="UNKNOWN",
            )
        )
        batch_op.add_column(
            sa.Column(
                "completeness_status",
                sa.String(length=32),
                nullable=False,
                server_default="INSUFFICIENT_DATA",
            )
        )
        batch_op.add_column(
            sa.Column(
                "solver_status",
                sa.String(length=32),
                nullable=False,
                server_default="INFEASIBLE",
            )
        )
        batch_op.add_column(sa.Column("selected_strategy", sa.String(length=32), nullable=True))
        batch_op.add_column(
            sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("result_snapshot_json", sa.Text(), nullable=False, server_default="{}")
        )


def downgrade() -> None:
    with op.batch_alter_table("shopping_plan_versions") as batch_op:
        batch_op.drop_column("result_snapshot_json")
        batch_op.drop_column("needs_review")
        batch_op.drop_column("selected_strategy")
        batch_op.drop_column("solver_status")
        batch_op.drop_column("completeness_status")
        batch_op.drop_column("affordability_status")
        batch_op.drop_column("protected_reserve_minor")
