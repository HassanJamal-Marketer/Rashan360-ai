# Rashan360 AI — Price Refresh Guide

## Weekly PBS Refresh Procedure
1. Run `.\.venv\Scripts\python.exe ..\scripts\refresh_pbs_prices.py --dry-run` from `E:\Rashan360\backend` to preview the latest `Annex_DD.MM.YYYY.xlsx` from `https://www.pbs.gov.pk/price-statistics/`.
2. Run without `--dry-run` to persist new observations transactionally and emit `PRICE_SNAPSHOT_IMPORTED` events for households with approved shopping plans.
3. Run `.\.venv\Scripts\python.exe ..\scripts\validate_price_data.py` to confirm zero negative/zero prices and updated `latest_observation_date`.

## Failure & Recovery Guarantees
- If `pbs.gov.pk` is unreachable, returns HTTP != 200, or changes workbook schema, the pipeline raises an error and rolls back without modifying existing historical observations.
- Re-importing an already-ingested publication is detected via SHA-256 `content_hash` + `dedup_key` and inserts `0` duplicates.
