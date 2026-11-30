"""Phase 1 baseline migration.

Revision ID: 0001_phase1_baseline
Revises:
Create Date: 2026-11-30
"""

from typing import Sequence, Union

revision: str = "0001_phase1_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Baseline revision establishing Alembic version tracking for Phase 1.

    Domain tables (products, observations, households, receipts, plans)
    will be introduced in Phase 3.
    """
    pass


def downgrade() -> None:
    """Revert baseline revision."""
    pass
