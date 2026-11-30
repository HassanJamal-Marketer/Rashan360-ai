# Rashan360 AI — Retailer Refresh & Manual Catalogue Import Guide

## 1. Automated Authorized Connector Refresh (Windows PowerShell)
```powershell
cd e:\Rashan360\backend
.\.venv\Scripts\python.exe -m app.ingestion.retailers.refresh --connector avenzo_lahore --max-items 35
```
Dry-run mode (validates without writing to SQLite):
```powershell
.\.venv\Scripts\python.exe -m app.ingestion.retailers.refresh --connector avenzo_lahore --max-items 20 --dry-run
```

## 2. Authorized Manual Catalogue Import (CSV or JSON)
Use `data/templates/retailer_catalogue_template.csv` as the schema reference (note: template rows are clearly labeled synthetic examples and must not be imported as real market data).

Validate only:
```powershell
cd e:\Rashan360
.\backend\.venv\Scripts\python.exe scripts\import_retailer_catalogue.py path\to\dated_catalogue.csv --validate-only
```
Import with provenance:
```powershell
.\backend\.venv\Scripts\python.exe scripts\import_retailer_catalogue.py path\to\dated_catalogue.csv
```
- No unauthenticated public HTTP administrative import endpoints are exposed.
- Duplicate runs are safely skipped via observation `dedup_key` and `source_documents.content_hash`.
- Failed runs preserve all previously valid observations and record `IngestionRun(status='failed')`.
