"""Phase 3 database, migration, FK enforcement, rollback, seed, and deletion tests."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.db import create_db_engine, create_session_factory
from app.models.base import utcnow
from app.models.household import BudgetCycle, Household, HouseholdSession
from app.models.operations import PantryItem
from app.models.pricing import PriceObservation
from app.services.seed import seed_reference_data

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _run_alembic(db_url: str, target: str = "head") -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    # Override settings.database_url via monkeypatch-free env or direct config option
    import os

    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = db_url
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        command.upgrade(cfg, target)
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev
        get_settings.cache_clear()


def test_clean_migration_and_upgrade_from_phase1(tmp_path: Path) -> None:
    """Verify upgrading from Phase 1 baseline to Phase 3 head succeeds cleanly."""
    db_url = f"sqlite:///{(tmp_path / 'phase1_to_3.db').as_posix()}"
    _run_alembic(db_url, "0001_phase1_baseline")
    _run_alembic(db_url, "head")

    engine = create_db_engine(db_url)
    try:
        with engine.connect() as conn:
            fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
            assert fk == 1
            tables = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                ).fetchall()
            }
            for required in (
                "household_sessions",
                "households",
                "budget_cycles",
                "cities",
                "canonical_products",
                "product_variants",
                "product_aliases",
                "price_observations",
                "notified_price_rules",
                "pantry_items",
                "grocery_requirements",
                "quotations",
                "receipts",
                "shopping_plans",
                "shopping_plan_versions",
                "purchases",
                "household_events",
                "consent_records",
            ):
                assert required in tables
    finally:
        engine.dispose()


def test_fk_constraints_check_constraints_and_idempotent_seed(tmp_path: Path) -> None:
    """Verify FK enforcement, invalid record rejection, dedup uniqueness, rollback, and seed idempotency."""
    db_url = f"sqlite:///{(tmp_path / 'constraints.db').as_posix()}"
    _run_alembic(db_url, "head")
    engine = create_db_engine(db_url)
    sf = create_session_factory(engine)
    try:
        with sf() as db:
            first = seed_reference_data(db)
            assert first["cities"] == 10
            assert first["categories"] == 13
            assert first["products"] == 17
            second = seed_reference_data(db)
            assert all(v == 0 for v in second.values())

            # Foreign key violation rejected
            bad_pantry = PantryItem(
                household_id="nonexistent-household-id",
                original_product_name="Sugar",
                available_quantity=Decimal("1"),
                unit="kg",
            )
            db.add(bad_pantry)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            # Check constraint rejects negative price observation
            bad_obs = PriceObservation(
                canonical_product_id="white_sugar",
                city_id="lahore",
                data_source_id="pbs_spi",
                price_kind="PBS_AVERAGE",
                amount_minor=-100,
                original_package_quantity=Decimal("1"),
                original_package_unit="kg",
                normalized_quantity=Decimal("1"),
                normalized_unit="kg",
                normalized_unit_price=Decimal("100.0000"),
                observation_date=date(2026, 11, 20),
                availability_status="unknown",
                dedup_key="bad-neg",
            )
            db.add(bad_obs)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            # Historical preservation + duplicate dedup_key rejection
            obs1 = PriceObservation(
                canonical_product_id="white_sugar",
                city_id="lahore",
                data_source_id="pbs_spi",
                price_kind="PBS_AVERAGE",
                amount_minor=15000,
                original_package_quantity=Decimal("1"),
                original_package_unit="kg",
                normalized_quantity=Decimal("1"),
                normalized_unit="kg",
                normalized_unit_price=Decimal("150.0000"),
                observation_date=date(2026, 11, 20),
                availability_status="unknown",
                dedup_key="pbs:white_sugar:lahore:2026-11-20",
            )
            obs2 = PriceObservation(
                canonical_product_id="white_sugar",
                city_id="lahore",
                data_source_id="pbs_spi",
                price_kind="PBS_AVERAGE",
                amount_minor=15500,
                original_package_quantity=Decimal("1"),
                original_package_unit="kg",
                normalized_quantity=Decimal("1"),
                normalized_unit="kg",
                normalized_unit_price=Decimal("155.0000"),
                observation_date=date(2026, 11, 27),
                availability_status="unknown",
                dedup_key="pbs:white_sugar:lahore:2026-11-27",
            )
            db.add_all([obs1, obs2])
            db.commit()

            dup_obs = PriceObservation(
                canonical_product_id="white_sugar",
                city_id="lahore",
                data_source_id="pbs_spi",
                price_kind="PBS_AVERAGE",
                amount_minor=15500,
                original_package_quantity=Decimal("1"),
                original_package_unit="kg",
                normalized_quantity=Decimal("1"),
                normalized_unit="kg",
                normalized_unit_price=Decimal("155.0000"),
                observation_date=date(2026, 11, 27),
                availability_status="unknown",
                dedup_key="pbs:white_sugar:lahore:2026-11-27",
            )
            db.add(dup_obs)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            # Household deletion preserves public official observations
            sess = HouseholdSession(
                token_hash="hash-del-test",
                expires_at=utcnow() + timedelta(days=7),
            )
            db.add(sess)
            db.flush()
            hh = Household(session_id=sess.id, city_id="lahore", household_size=5)
            db.add(hh)
            db.flush()
            db.add(
                BudgetCycle(
                    household_id=hh.id,
                    cycle_start_date=date(2026, 11, 1),
                    reset_date=date(2026, 12, 1),
                    allocated_budget_minor=2500000,
                )
            )
            db.commit()

            db.delete(hh)
            db.commit()

            remaining_public = db.scalars(
                select(PriceObservation).where(
                    PriceObservation.optional_household_id.is_(None)
                )
            ).all()
            assert len(remaining_public) == 2
    finally:
        engine.dispose()
