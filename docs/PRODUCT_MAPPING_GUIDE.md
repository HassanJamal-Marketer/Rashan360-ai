# Rashan360 AI — PBS Product Mapping Guide

## Mapping Version: `pbs_spi_map_v1` (`backend/app/ingestion/pbs/mapper.py`)
Every imported PBS Weekly SPI grocery row is mapped explicitly and deterministically — never by unverified fuzzy guessing:
- `Wheat Flour Bag` (`20 kg`) -> `wheat_flour` (`20 kg`, normalized `/kg`)
- `Rice Basmati Broken (Average Quality)` (`1 kg`) -> `basmati_rice` (`1 kg`)
- `Rice IRRI-6/9 (Sindh/Punjab)` (`1 kg`) -> `other_rice` (`1 kg`)
- `Chicken Farm Broiler (Live)` (`1 kg`) -> `chicken` (`1 kg`)
- `Milk fresh (Un-boiled)` (`1 L`) -> `fresh_milk` (`1 L`)
- `Eggs Hen (Farm)` (`1 dozen` -> `12 unit`) -> `eggs` (`12 unit`, normalized `/unit`)
- `Cooking Oil DALDA or Other Similar Brand (SN), 5 Litre Tin` (`5 L`) -> `cooking_oil` (`5 L`)
- `Vegetable Ghee DALDA/HABIB 2.5 kg Tin` (`2.5 kg`) & `1 kg Pouch` (`1 kg`) -> `vegetable_ghee` (kept distinct by `source_reference` & package spec)
- `Pulse Masoor / Moong / Mash (Washed)` (`1 kg`) -> `lentils` (kept distinct by `source_reference`)
- `Pulse Gram` (`1 kg`) -> `chickpeas` (`1 kg`)
- `Potatoes`, `Onions`, `Tomatoes`, `Sugar Refined`, `Garlic (Lehsun)` (`1 kg`) -> respective canonical products
- `Tea Lipton Yellow Label 190 gm Packet` (`190 g` -> `0.19 kg`) -> `tea`

Non-grocery SPI items (cigarettes, textiles, footwear, utilities, hotel meals, fuel) remain cleanly unmapped (`records_unmapped = 544` per workbook) and are never published into grocery price tables.
