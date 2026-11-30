# PBS Source Audit (Phase 4)

- **Official Source Page**: `https://www.pbs.gov.pk/price-statistics/`
- **Robots.txt Policy**: `https://www.pbs.gov.pk/robots.txt` -> `User-agent: *` / `Disallow:` (public open access).
- **Retrieval Date**: `2026-11-30`

## Authentic Documents Retrieved & Inspected
| File | Official URL | Publication / Observation Date | Size (bytes) | SHA-256 (prefix) |
| :--- | :--- | :--- | :---: | :--- |
| `Annex_26.11.2026.xlsx` | `https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_26.11.2026.xlsx` | `2026-11-26` | 55,403 | `a39f4349be39d93c...` |
| `Annex_19.11.2026.xlsx` | `https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_19.11.2026.xlsx` | `2026-11-19` | 57,207 | `2f4a76cac5624c0d...` |
| `Annex_12.11.2026.xlsx` | `https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_12.11.2026.xlsx` | `2026-11-12` | 55,912 | `38b0dc506114912a...` |

## Workbook Schema (`Appendix-A`)
- **Worksheets**: `Appendix-A` (consumer prices of 51 essential items across 17 cities) and `Appendix-B` (fertilizer, cement, CNG).
- **Layout**: Three stacked horizontal city blocks (`R003`: codes 01–07, `R061`: codes 08–14, `R119`: codes 15–17 + National Average summary). Each city block provides 3 columns: `MIN`, `AVG`, `MAX` in PKR.
- **City Coverage (17 Official PBS Cities)**: Islamabad (01), Rawalpindi (02), Gujranwala (03), Sialkot (04), Lahore (05), Faisalabad (06), Sargodha (07), Multan (08), Bahawalpur (09), Karachi (10), Hyderabad (11), Sukkur (12), Larkana (13), Peshawar (14), Bannu (15), Quetta (16), Khuzdar (17).
- **Price Types Available**: `PBS_MINIMUM`, `PBS_AVERAGE`, `PBS_MAXIMUM` (surveyed weekly market prices — never legal maximums).
- **Data Quality Observations**: Unavailable city items (e.g., Rice IRRI-6/9 in Gujranwala, Sialkot, Lahore) are encoded as `0, 0, 0` and are explicitly rejected by our parser (`missing_or_zero_observation`). Several packaged items encode their weight inside `DESCRIPTION` while `UNIT` says `Each` (e.g., `Cooking Oil DALDA..., 5 Litre Tin` -> `5 L`).
- **Ingestion Strategy**: Deterministic `openpyxl` parser (`pbs_spi_xlsx_v1`) with dynamic `SL.` / `MIN|AVG|MAX` header detection, explicit versioned grocery mapping (`pbs_spi_map_v1`), and SHA-256 + `dedup_key` duplicate prevention.
