# Rashan360 AI — Data Sources & Integrity Policy

## 1. Mandatory Price Observation Metadata
Every real price observation ingested in Phases 3–5 must store:
- Product identity, specification/grade, and brand (when relevant)
- Package quantity and unit of measurement
- Original price, normalized unit price, and currency (`PKR`)
- City and store/branch (when verified)
- Price source type (one of the 8 canonical types below)
- Source URL or user-provided evidence reference
- Observation date, retrieval date, and validity period (when applicable)
- Freshness status and verification status

## 2. Canonical Price Source Types
1. `pbs_surveyed_min` — PBS surveyed market minimum
2. `pbs_surveyed_avg` — PBS surveyed market average
3. `pbs_surveyed_max` — PBS surveyed market maximum
4. `official_notified_max` — Official notified maximum (legal ceiling where applicable)
5. `retailer_advertised` — Retailer advertised price
6. `user_reported_quotation` — User-reported local shop quotation
7. `user_confirmed_receipt` — User-confirmed receipt price
8. `synthetic_demo` — Synthetic demonstration data (strictly isolated; never silently mixed with real data)

## 3. Official Starting Sources (Phase 4)
- **Pakistan Bureau of Statistics (PBS)**: `https://www.pbs.gov.pk/price-statistics/`
- **Directorate of Industries, Punjab**: `https://doi.punjab.gov.pk/prices`

## 4. Candidate Supermarket Sources — Lahore Pilot (Phase 5)
- Al-Fatah: `https://alfatah.pk/`
- Metro Cash & Carry Pakistan: `https://www.metro.pk/`
- Carrefour Pakistan: `https://www.carrefour.pk/`
- Avenzo: `https://www.getavenzo.com/`

> **Policy**: Do not assume automated retrieval is permitted. Audit `robots.txt`, terms of access, and technical accessibility before implementing connectors in Phase 5. Support verified manual/catalogue imports whenever automated retrieval is unavailable or restricted.

## 5. Strict Anti-Fabrication & Financial Precision Rules
- Never fabricate prices, store availability, locations, legal limits, source URLs, historical trends, or savings.
- Never treat a PBS surveyed average as a legal maximum price.
- Use fixed-precision arithmetic (`Decimal` / integer paisa) for all totals, subtotals, unit prices, and savings.
