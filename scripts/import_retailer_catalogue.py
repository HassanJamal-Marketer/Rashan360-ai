"""CLI to import an authorized manual retailer CSV or JSON catalogue with provenance and validation."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings
from app.db import create_db_engine, create_session_factory
from app.ingestion.retailers.catalogue_importer import import_manual_file
from app.ingestion.retailers.registry import seed_verified_retailer_directory


def main() -> None:
    parser = argparse.ArgumentParser(description="Import authorized manual retail catalogue (CSV/JSON).")
    parser.add_argument("file_path", type=Path, help="Path to CSV or JSON catalogue file.")
    parser.add_argument("--data-source-id", default="retailer_manual_import")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    engine = create_db_engine(get_settings().database_url)
    SessionFactory = create_session_factory(engine)
    with SessionFactory() as db:
        seed_verified_retailer_directory(db)
        summary = import_manual_file(
            db,
            args.file_path,
            data_source_id=args.data_source_id,
            dry_run=args.dry_run,
            validate_only=args.validate_only,
        )
    print(json.dumps(asdict(summary), indent=2, default=str))


if __name__ == "__main__":
    main()
