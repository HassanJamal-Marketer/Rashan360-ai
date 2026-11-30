"""CLI tool to import verified official district price notifications from CSV."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.db import create_db_engine, create_session_factory  # noqa: E402
from app.ingestion.notified.importer import import_notified_csv  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Import verified district notified price rules from CSV.")
    parser.add_argument("--file", required=True, help="Path to verified notified CSV file")
    parser.add_argument("--dry-run", action="store_true", help="Validate without persisting to DB")
    args = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    sf = create_session_factory(engine)
    try:
        with sf() as db:
            report = import_notified_csv(db, Path(args.file), dry_run=args.dry_run)
            print(json.dumps(asdict(report), indent=2))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
