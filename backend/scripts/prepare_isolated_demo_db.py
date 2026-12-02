"""Create a clean, isolated public demonstration SQLite database.

Copies ONLY verified public reference & market observation tables from the local
authentic database. NEVER copies private household, session, budget, purchase,
receipt, quotation, or assistant conversation records.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from scripts.init_production_db import init_production_database  # noqa: E402

PUBLIC_TABLES_IN_ORDER = [
    "cities",
    "product_categories",
    "canonical_products",
    "brands",
    "product_variants",
    "product_aliases",
    "data_sources",
    "retailers",
    "stores",
    "retailer_products",
    "source_documents",
    "ingestion_runs",
    "price_observations",
]

PRIVATE_TABLES_MUST_BE_EMPTY = [
    "household_sessions",
    "households",
    "budget_cycles",
    "purchases",
    "receipts",
    "quotations",
    "assistant_conversations",
]


def prepare_isolated_demo_db(
    source_db: Path | None = None,
    target_db: Path | None = None,
) -> dict[str, object]:
    src_path = (source_db or (BACKEND_DIR / "rashan360.db")).resolve()
    dst_path = (target_db or (BACKEND_DIR / "demo_public.db")).resolve()

    # Recreate clean target DB from scratch
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(dst_path) + suffix)
        if p.exists():
            p.unlink()

    dst_url = f"sqlite:///{dst_path.as_posix()}"
    init_production_database(dst_url)

    src_conn = sqlite3.connect(src_path)
    dst_conn = sqlite3.connect(dst_path)
    try:
        dst_conn.execute("PRAGMA foreign_keys=OFF")
        copied: dict[str, int] = {}
        for table in PUBLIC_TABLES_IN_ORDER:
            cols = [r[1] for r in dst_conn.execute(f"PRAGMA table_info({table})").fetchall()]
            if not cols:
                continue
            col_list = ", ".join(cols)
            placeholders = ", ".join(["?"] * len(cols))
            rows = src_conn.execute(f"SELECT {col_list} FROM {table}").fetchall()
            dst_conn.execute(f"DELETE FROM {table}")
            if rows:
                dst_conn.executemany(
                    f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})", rows
                )
            copied[table] = len(rows)
        dst_conn.commit()
        dst_conn.execute("PRAGMA foreign_keys=ON")

        integrity = dst_conn.execute("PRAGMA integrity_check").fetchone()[0]
        fk_violations = len(dst_conn.execute("PRAGMA foreign_key_check").fetchall())
        ds_counts = dict(
            dst_conn.execute(
                "SELECT data_source_id, count(1) FROM price_observations GROUP BY data_source_id"
            ).fetchall()
        )
        private_counts = {
            t: dst_conn.execute(f"SELECT count(1) FROM {t}").fetchone()[0]
            for t in PRIVATE_TABLES_MUST_BE_EMPTY
        }
    finally:
        src_conn.close()
        dst_conn.close()

    assert integrity == "ok", f"Integrity check failed: {integrity}"
    assert fk_violations == 0, f"FK violations: {fk_violations}"
    assert all(v == 0 for v in private_counts.values()), f"Private leak: {private_counts}"

    return {
        "target_db": str(dst_path),
        "integrity": integrity,
        "fk_violations": fk_violations,
        "price_observations_by_source": ds_counts,
        "private_table_counts": private_counts,
        "copied_public_tables": copied,
    }


if __name__ == "__main__":
    result = prepare_isolated_demo_db()
    print("ISOLATED_DEMO_DB_READY:", result)
