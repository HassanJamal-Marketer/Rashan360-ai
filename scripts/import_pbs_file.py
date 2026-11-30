"""CLI tool to import a local authentic PBS Weekly SPI Excel file (supports --dry-run)."""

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
from app.ingestion.pbs.pipeline import import_pbs_excel_file  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Import an authentic PBS Weekly SPI Excel Annexure.")
    parser.add_argument("--file", required=True, help="Path to local PBS Annex_DD.MM.YYYY.xlsx file")
    parser.add_argument("--url", default=None, help="Official PBS source document URL")
    parser.add_argument("--dry-run", action="store_true", help="Parse and validate without writing to DB")
    args = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    sf = create_session_factory(engine)
    try:
        with sf() as db:
            report = import_pbs_excel_file(
                db,
                Path(args.file),
                document_url=args.url,
                dry_run=args.dry_run,
            )
            print(json.dumps(asdict(report), indent=2))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
