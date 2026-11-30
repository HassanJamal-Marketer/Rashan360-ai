"""CLI validation script for imported Rashan360 official price observations."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import func, select

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.db import create_db_engine, create_session_factory  # noqa: E402
from app.models.catalog import City  # noqa: E402
from app.models.pricing import (  # noqa: E402
    DataSource,
    NotifiedPriceRule,
    PriceObservation,
    SourceDocument,
)


def main() -> None:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    sf = create_session_factory(engine)
    try:
        with sf() as db:
            obs_total = db.scalar(
                select(func.count())
                .select_from(PriceObservation)
                .where(PriceObservation.is_demo.is_(False))
            ) or 0
            distinct_dates = db.scalars(
                select(PriceObservation.observation_date)
                .where(PriceObservation.is_demo.is_(False))
                .distinct()
                .order_by(PriceObservation.observation_date.desc())
            ).all()
            verified_cities = db.scalar(
                select(func.count())
                .select_from(City)
                .where(City.verification_status == "verified_pbs")
            ) or 0
            docs_count = db.scalar(select(func.count()).select_from(SourceDocument)) or 0
            notified_count = db.scalar(select(func.count()).select_from(NotifiedPriceRule)) or 0
            zero_or_neg = db.scalar(
                select(func.count())
                .select_from(PriceObservation)
                .where(PriceObservation.amount_minor <= 0)
            ) or 0
            sources = [
                {"id": s.id, "status": s.verification_status}
                for s in db.scalars(select(DataSource)).all()
            ]

            print(
                json.dumps(
                    {
                        "official_observations": obs_total,
                        "distinct_observation_dates": [d.isoformat() for d in distinct_dates],
                        "verified_pbs_cities": verified_cities,
                        "source_documents": docs_count,
                        "notified_rules": notified_count,
                        "zero_or_negative_prices": zero_or_neg,
                        "data_sources": sources,
                    },
                    indent=2,
                )
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
