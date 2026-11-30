# PBS Ingestion & Refresh Guide

## CLI Commands (Windows PowerShell)
```powershell
cd E:\Rashan360\backend

# 1. Discover official PBS links
.\.venv\Scripts\python.exe ..\scripts\discover_pbs_sources.py

# 2. Dry-run import of a local authentic PBS Excel Annexure (no DB writes)
.\.venv\Scripts\python.exe ..\scripts\import_pbs_file.py --file ..\data\raw\pbs\Annex_26.11.2026.xlsx --url https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_26.11.2026.xlsx --dry-run

# 3. Real transactional import
.\.venv\Scripts\python.exe ..\scripts\import_pbs_file.py --file ..\data\raw\pbs\Annex_26.11.2026.xlsx --url https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_26.11.2026.xlsx

# 4. Refresh latest PBS Weekly SPI from pbs.gov.pk
.\.venv\Scripts\python.exe ..\scripts\refresh_pbs_prices.py

# 5. Validate imported records & freshness
.\.venv\Scripts\python.exe ..\scripts\validate_price_data.py

# 6. Optional verified manual district notification CSV import
.\.venv\Scripts\python.exe ..\scripts\import_notified_prices.py --file path\to\verified.csv --dry-run
```

## Duplicate & Failure Safety
- Every document is SHA-256 hashed in `source_documents`, and every observation carries a unique `dedup_key` (`pbs_spi:<date>:<city>:<product>:<item_no>:<kind>`). Re-importing the same workbook inserts `0` rows and emits `0` duplicate events.
- If a download or parse fails, no existing historical records are modified or deleted.
