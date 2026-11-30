# Phase 4 Authentic Data Quality Report

## Imported Dataset Summary (`backend/rashan360.db`)
- **Authentic Source Documents**: 3 (`Annex_12.11.2026.xlsx`, `Annex_19.11.2026.xlsx`, `Annex_26.11.2026.xlsx`)
- **Total Valid Official Observations**: **2,880** (960 per week across 3 price kinds: `PBS_MINIMUM`, `PBS_AVERAGE`, `PBS_MAXIMUM`)
- **Verified Official PBS Cities**: **17** (codes `01`–`17`)
- **Rejected Rows per Workbook**: 3 (`Rice IRRI-6/9` in Gujranwala, Sialkot, Lahore — encoded as `0, 0, 0` in official Excel -> rejected as `missing_or_zero_observation`)
- **Unmapped Non-Grocery / Review Queue Rows per Workbook**: 544 (textiles, footwear, cigarettes, utilities, hotel meals, fuel — intentionally excluded from household grocery catalog)
- **Zero or Negative Prices in DB**: `0`

## Manual Cell-to-Database Cross-Check (12 Observations)
Every record below was independently verified by reading the raw `openpyxl` cell directly from the official PBS Excel file and comparing it against SQLite `price_observations`:

| Source Document | Worksheet & Row | City | Commodity | Package | Excel Price (PKR) | Imported DB Price (PKR) | Normalized Unit Price | Result |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `Annex_26.11.2026.xlsx` | Appendix-A R7 | Lahore | Wheat Flour Bag (AVG) | 20 kg | 2830.03 | 2830.03 | 141.5015 / kg | **MATCH** |
| `Annex_26.11.2026.xlsx` | Appendix-A R7 | Islamabad | Wheat Flour Bag (MIN) | 20 kg | 3666.67 | 3666.67 | 183.3335 / kg | **MATCH** |
| `Annex_26.11.2026.xlsx` | Appendix-A R7 | Sargodha | Wheat Flour Bag (MAX) | 20 kg | 3467.00 | 3467.00 | 173.3500 / kg | **MATCH** |
| `Annex_26.11.2026.xlsx` | Appendix-A R14 | Lahore | Milk fresh (Un-boiled) (AVG) | 1 L | 218.02 | 218.02 | 218.0200 / L | **MATCH** |
| `Annex_26.11.2026.xlsx` | Appendix-A R17 | Lahore | Eggs Hen (Farm) (AVG) | 1 dozen | 307.00 | 307.00 | 25.5833 / unit | **MATCH** |
| `Annex_26.11.2026.xlsx` | Appendix-A R19 | Lahore | Cooking Oil DALDA 5L Tin (AVG) | 5 L | 3115.00 | 3115.00 | 623.0000 / L | **MATCH** |
| `Annex_26.11.2026.xlsx` | Appendix-A R30 | Lahore | Sugar Refined (AVG) | 1 kg | 144.03 | 144.03 | 144.0300 / kg | **MATCH** |
| `Annex_26.11.2026.xlsx` | Appendix-A R35 | Lahore | Tea Lipton 190 gm Packet (AVG) | 190 g | 469.41 | 469.41 | 2470.5789 / kg | **MATCH** |
| `Annex_26.11.2026.xlsx` | Appendix-A R65 | Karachi | Wheat Flour Bag (AVG) | 20 kg | 3426.81 | 3426.81 | 171.3405 / kg | **MATCH** |
| `Annex_26.11.2026.xlsx` | Appendix-A R123 | Quetta | Wheat Flour Bag (AVG) | 20 kg | 3584.99 | 3584.99 | 179.2495 / kg | **MATCH** |
| `Annex_19.11.2026.xlsx` | Appendix-A R7 | Lahore | Wheat Flour Bag (AVG) | 20 kg | 2551.02 | 2551.02 | 127.5510 / kg | **MATCH** |
| `Annex_12.11.2026.xlsx` | Appendix-A R7 | Lahore | Wheat Flour Bag (AVG) | 20 kg | 2477.84 | 2477.84 | 123.8920 / kg | **MATCH** |

**Audit Outcome**: **12 / 12 exact matches (100% fidelity).**
