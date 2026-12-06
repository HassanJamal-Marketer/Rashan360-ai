"""Idempotent production database initialization for Rashan360 AI.

Responsibilities:
1. Ensure SQLite parent directory exists (when using sqlite:///).
2. Apply Alembic migrations safely (`alembic upgrade head`).
3. Seed canonical product catalog & supported cities idempotently.
4. NEVER copy private household records or inject synthetic demo fixtures.
"""

from __future__ import annotations

import gzip
import json
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.db import create_db_engine, create_session_factory  # noqa: E402
from app.models.catalog import CanonicalProduct, City  # noqa: E402
from app.models.pricing import PriceObservation  # noqa: E402
from app.services.seed import seed_reference_data  # noqa: E402

PUBLIC_MARKET_SEED_PATH = BACKEND_DIR / "app" / "data" / "public_market_seed.json.gz"
_SEED_TABLE_ORDER = (
    "cities",
    "canonical_products",
    "brands",
    "product_variants",
    "data_sources",
    "source_documents",
    "ingestion_runs",
    "retailers",
    "stores",
    "price_observations",
)


def _seed_public_market_snapshot_if_empty(engine) -> int:
    """Load authentic public PBS + Avenzo observations if price_observations is empty."""
    if not PUBLIC_MARKET_SEED_PATH.is_file():
        return 0
    with engine.begin() as conn:
        existing_obs = conn.execute(
            text("SELECT COUNT(*) FROM price_observations")
        ).scalar() or 0
        if existing_obs > 0:
            return int(existing_obs)

        with gzip.open(PUBLIC_MARKET_SEED_PATH, "rt", encoding="utf-8") as fh:
            payload = json.load(fh)

        for table in _SEED_TABLE_ORDER:
            rows = payload.get(table) or []
            if not rows:
                continue
            cols = list(rows[0].keys())
            col_list = ", ".join(cols)
            param_list = ", ".join(f":{c}" for c in cols)
            stmt = text(f"INSERT OR IGNORE INTO {table} ({col_list}) VALUES ({param_list})")
            conn.execute(stmt, rows)

        return int(
            conn.execute(text("SELECT COUNT(*) FROM price_observations")).scalar() or 0
        )


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    if not database_url.startswith("sqlite:///"):
        return
    raw_path = database_url[len("sqlite:///") :]
    if raw_path in ("", ":memory:"):
        return
    db_path = Path(raw_path)
    if not db_path.is_absolute():
        db_path = (BACKEND_DIR / db_path).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)


def init_production_database(database_url: str | None = None) -> dict[str, int | str]:
    """Run Alembic migrations and idempotent public catalog seeding."""
    settings = get_settings()
    url = database_url or settings.database_url
    _ensure_sqlite_parent_dir(url)

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    command.upgrade(alembic_cfg, "head")

    engine = create_db_engine(url)
    session_factory = create_session_factory(engine)
    try:
        with session_factory() as db:
            seed_reference_data(db)
        price_obs_count = _seed_public_market_snapshot_if_empty(engine)
        with session_factory() as db:
            cities_count = db.scalar(select(func.count()).select_from(City)) or 0
            products_count = (
                db.scalar(select(func.count()).select_from(CanonicalProduct)) or 0
            )
            price_obs_count = (
                db.scalar(select(func.count()).select_from(PriceObservation)) or 0
            )
    finally:
        engine.dispose()

    return {
        "status": "ok",
        "cities_count": int(cities_count),
        "products_count": int(products_count),
        "price_observations_count": int(price_obs_count),
    }


if __name__ == "__main__":
    summary = init_production_database()
    print(f"Rashan360 DB initialized: {summary}")
