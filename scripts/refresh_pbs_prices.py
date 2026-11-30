"""CLI tool to safely download and import the latest PBS Weekly SPI Excel Annexure."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.db import create_db_engine, create_session_factory  # noqa: E402
from app.ingestion.downloader import SafeSourceDownloader  # noqa: E402
from app.ingestion.pbs.pipeline import import_pbs_excel_file  # noqa: E402

ANNEX_URL_RE = re.compile(
    r"https://www\.pbs\.gov\.pk/wp-content/uploads/[^\"'\s<>]*Annex_\d{2}\.\d{2}\.\d{4}\.xlsx",
    re.IGNORECASE,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh latest authentic PBS Weekly SPI prices.")
    parser.add_argument("--dry-run", action="store_true", help="Validate without persisting to DB")
    args = parser.parse_args()

    with httpx.Client(timeout=25.0, follow_redirects=True) as client:
        html = client.get("https://www.pbs.gov.pk/price-statistics/").text
    urls = sorted(set(ANNEX_URL_RE.findall(html)), reverse=True)
    if not urls:
        print("No Annex_DD.MM.YYYY.xlsx link discovered on https://www.pbs.gov.pk/price-statistics/.")
        sys.exit(1)

    latest_url = urls[0]
    downloader = SafeSourceDownloader(REPO_ROOT / "data" / "raw" / "pbs")
    doc = downloader.download(latest_url)

    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    sf = create_session_factory(engine)
    try:
        with sf() as db:
            report = import_pbs_excel_file(
                db, doc.file_path, document_url=doc.final_url, dry_run=args.dry_run
            )
            print(json.dumps(asdict(report), indent=2))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
