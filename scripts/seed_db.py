"""CLI script to idempotently seed Rashan360 Phase 3 reference data."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.db import create_db_engine, create_session_factory  # noqa: E402
from app.services.seed import seed_reference_data  # noqa: E402


def main() -> None:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        with session_factory() as db:
            counts = seed_reference_data(db)
            print(f"Seed complete (inserted): {counts}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
