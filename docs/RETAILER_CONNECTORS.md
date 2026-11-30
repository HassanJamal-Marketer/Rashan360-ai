# Rashan360 AI — Retailer Connector Architecture

## Package Layout (`backend/app/ingestion/retailers/`)
- `base.py`: `RetailerConnector` ABC, `RawRetailRecord`, `NormalizedRetailRecord`, `RetailerCoverage`, `RetailImportSummary`, and deterministic `evaluate_promotional_offer()`.
- `normalizer.py`: `RetailProductNormalizer` reusing Phase 3 `ProductNormalizer`, `ProductMatcher`, and `UnitConverter` with strict formulation guards (never merges oil with ghee, fresh milk with powdered/UHT milk, or basmati with IRRI).
- `validator.py`: Strict validation of positive PKR prices, units, `location_scope`, availability, and offer date windows.
- `catalogue_importer.py`: Transactional importer (`RetailCatalogueImporter`) supporting both live connectors and authorized manual CSV/JSON catalogues, with SHA-256 content-hash deduplication, observation-level deduplication, rollback safety, failed `IngestionRun` recording, and idempotent `RETAIL_PRICE_SNAPSHOT_IMPORTED` events.
- `registry.py`: Approved connector registry and idempotent verified retailer/store directory seeder.
- `connectors/avenzo.py`: Authentic **Class C** Avenzo connector (`avenzo_lahore`, `parser_version = avenzo_jsonld_v1`) with SSRF allowlist, robots.txt compliance, polite rate limiting, max response size, and `schema.org/Product` JSON-LD parsing.
- `refresh.py`: Repeatable CLI (`python -m app.ingestion.retailers.refresh`).
