# Phase 5 Authentic Retailer Price Verification Report

> **Verification Date**: 2026-11-30  
> **Live Source**: Avenzo Lahore Online Grocery (`https://www.getavenzo.com`, Class C permitted `sitemap.xml` + `schema.org/Product` JSON-LD)  
> **Database**: `backend/rashan360.db`

## Import Summary
- **Records processed**: `55`
- **Authentic retail price observations inserted**: **`42`** (`price_kind = RETAILER_ADVERTISED`, `location_scope = DELIVERY_AREA_VERIFIED`, `city_id = lahore`)
- **Rejected rows**: `8` (missing or vague package quantity/unit such as `50 Sachets`, `4 Pck`, `1 Litr` typo, `Daal Moth` without weight)
- **Unmapped review queue**: `5` (non-staple or fuzzy items held for review: pet food, frozen parathas/nuggets, `Rice Kaiyanat 1kg`)
- **Zero/negative prices in DB**: `0`
- **Existing PBS official observations preserved**: `2,880` (untouched)

## Manual Live Source-to-Database Cross-Check (10 Observations)
Every record below was independently verified by re-fetching its live public `product_url` JSON-LD on `https://www.getavenzo.com` and comparing against SQLite `price_observations`:

| SKU | Original Product Name | Brand | Package | Live Advertised Price (PKR) | Imported DB Price (PKR) | Normalized Unit Price | Obs Date | Location Scope | Source URL | Result |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- | :---: |
| `SKU-00103` | Mezan Banaspti Ghee 1kg | Mezan | 1 kg | 522.00 | 522.00 | 522.0000 / kg | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/mezan-banaspti-ghee-1kg | **MATCH** |
| `SKU-00104` | Mezan Cooking Oil 1kg | Mezan | 1 kg | 576.00 | 576.00 | 576.0000 / kg | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/mezan-cooking-oil-1kg | **MATCH** |
| `SKU-00105` | Dalda Cooking Oil 1 kg | Dalda | 1 kg | 584.00 | 584.00 | 584.0000 / kg | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/dalda-cooking-oil-1-kg | **MATCH** |
| `SKU-00110` | Eggs Pack Of 3 (90 Eggs) | Avenzo | 90 unit | 2835.00 | 2835.00 | 31.5000 / unit | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/eggs-pack-of-3-90-eggs | **MATCH** |
| `SKU-00146` | Sugar 1kg | Avenzo | 1 kg | 152.00 | 152.00 | 152.0000 / kg | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/sugar-1kg | **MATCH** |
| `SKU-00172` | Tapal Danedar Tea 170 gm | Tapal Danedar | 170 gm | 380.00 | 380.00 | 2235.2941 / kg | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/tapal-danedar-tea-170-gm | **MATCH** |
| `SKU-00173` | Tapal Danedar Tea 350 gm | Tapal Danedar | 350 gm | 713.00 | 713.00 | 2037.1429 / kg | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/tapal-danedar-tea-350-gm | **MATCH** |
| `SKU-00174` | Tapal Danedar 430 gm | Tapal Danedar | 430 gm | 903.00 | 903.00 | 2100.0000 / kg | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/tapal-danedar-430-gm | **MATCH** |
| `SKU-00175` | Tapal Danedar 45 gm | Tapal Danedar | 45 gm | 95.00 | 95.00 | 2111.1111 / kg | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/tapal-danedar-45-gm | **MATCH** |
| `SKU-00176` | Tapal Danedar 85 gm | Tapal Danedar | 85 gm | 190.00 | 190.00 | 2235.2941 / kg | 2026-11-30 | `DELIVERY_AREA_VERIFIED` | https://www.getavenzo.com/products/tapal-danedar-85-gm | **MATCH** |

**Outcome**: **10 / 10 exact matches (100% fidelity).**
