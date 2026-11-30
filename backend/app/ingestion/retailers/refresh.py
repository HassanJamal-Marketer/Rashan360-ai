"""Repeatable CLI for authorized retailer price refreshes: python -m app.ingestion.retailers.refresh."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import date

from app.config import get_settings
from app.db import create_db_engine, create_session_factory
from app.ingestion.retailers.catalogue_importer import RetailCatalogueImporter
from app.ingestion.retailers.registry import (
    CONNECTORS,
    get_connector,
    seed_verified_retailer_directory,
)
from app.models.base import utcnow
from app.models.pricing import DataSource, IngestionRun


def run_retailer_refresh(
    connector_id: str = "avenzo_lahore",
    *,
    max_items: int = 35,
    dry_run: bool = False,
) -> dict:
    connector = get_connector(connector_id)
    engine = create_db_engine(get_settings().database_url)
    SessionFactory = create_session_factory(engine)
    with SessionFactory() as db:
        seed_verified_retailer_directory(db)
        try:
            records, source_url, raw_bytes = connector.fetch_and_parse(max_items=max_items)
        except Exception as exc:
            # Record failed IngestionRun cleanly without touching previously valid observations
            if not dry_run and db.get(DataSource, connector.data_source_id) is not None:
                db.add(
                    IngestionRun(
                        data_source_id=connector.data_source_id,
                        status="failed",
                        completed_at=utcnow(),
                        error_summary=f"Connector fetch failed: {exc}"[:1000],
                    )
                )
                db.commit()
            raise

        importer = RetailCatalogueImporter()
        summary = importer.import_records(
            db,
            records,
            data_source_id=connector.data_source_id,
            retailer_name=connector.retailer_name,
            document_title=f"{connector.retailer_name} Public Catalogue Snapshot ({date.today().isoformat()})",
            document_url=source_url,
            raw_content_bytes=raw_bytes,
            file_type="json",
            parser_version=connector.parser_version,
            dry_run=dry_run,
        )
        return asdict(summary)


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh authorized retailer prices into Rashan360.")
    parser.add_argument(
        "--connector",
        default="avenzo_lahore",
        choices=sorted(CONNECTORS.keys()),
        help="Approved retailer connector ID.",
    )
    parser.add_argument("--max-items", type=int, default=35, help="Maximum product pages to fetch.")
    parser.add_argument("--dry-run", action="store_true", help="Parse and validate without writing to DB.")
    args = parser.parse_args()

    result = run_retailer_refresh(
        connector_id=args.connector,
        max_items=args.max_items,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
