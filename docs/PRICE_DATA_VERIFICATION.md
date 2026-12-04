# Rashan360 AI — Official Price Data Verification (Phase 14.6)

**Verification Date**: 2026-12-03  
**Official PBS Portal Verified**: https://www.pbs.gov.pk/content/weekly-sensitive-price-indicator-spi-for-the-week-ended-on-26-11-2026 (confirmed latest published 2026 weekly release as of 2026-12-03).

---

## 1. Original Official PBS Weekly SPI Documents (`data/raw/pbs/`)
- `Annex_12.11.2026.xlsx`, `Annex_19.11.2026.xlsx`, `Annex_26.11.2026.xlsx` — SHA-256 hashes recorded in `scratch/final_uat/price_audit_summary.json`.
- **Total Authentic PBS Observations**: `2,880` across **17 verified PBS cities** and **16 staple commodities** (`15/15` PricePulse dropdown commodities verified returning non-empty normalized prices with clickable `pbs.gov.pk` links).
- **Excel → DB → Live Public API Audit**: `36` observations sampled in `scratch/final_uat/price_audit.csv`; `20/20` top-block city cells (Islamabad, Rawalpindi, Lahore, Faisalabad, Sargodha) matched exact `0.00` PKR difference between original Excel cells, `demo_public.db`, and live public API.
- **Representative Lahore Sugar (`2026-11-26`)**: Min `PKR 140.00/kg`, Avg `PKR 144.03/kg`, Max `PKR 150.00/kg` — explicitly labeled as statistical market benchmark, **never** legal maximum.
- **Authentic 4-Staple Lahore Basket (`10kg` flour + `3L` oil + `2kg` sugar + `2kg` basmati rice, DB-reconstructed)**: `2026-11-12` = `PKR 3,840.32` → `2026-11-26` = `PKR 4,029.02` (`+PKR 188.70`, `+4.91%`).

## 2. Retailer & Notified-Price Coverage
- **Avenzo (Lahore Pilot)**: `42` authentic observations (`2026-11-30`), each with verified `getavenzo.com` product URL (`5/5` bounded live HTTP `HEAD` spot-checks returned `HTTP 200`).
- **METRO, Carrefour, Al-Fatah, Imtiaz**: Zero fabricated prices; manual catalog import (`data/templates/retailer_catalogue_template.csv`) + private Kiryana quotations supported.
- **Punjab DOI Notified Maximums**: **BLOCKED** externally (no automated public feed); app honestly reports official notified price unavailable and never claims legal violations from PBS averages.
