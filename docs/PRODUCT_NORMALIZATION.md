# Rashan360 AI — Product Normalization & Matching

## 1. Multilingual Normalizer (`backend/app/services/product_normalizer.py`)
- Unicode NFC normalization and Urdu/Arabic digit conversion (`۰۱۲۳۴۵۶۷۸۹` / `٠١٢٣٤٥٦٧٨٩` -> `0-9`).
- Preserves original source text and meaningful brand/grade/specification tokens.
- Extracts unambiguous single quantities (`Cheeni 1000gm`, `چینی ۱ کلو`, `Aata 20KG`, `Cooking Oil 5 LTR`, `Anday 1 Darjan`, `Doodh 1000 ML`) and multipacks (`6 x 500 ml`).
- Never invents missing quantities or brands.

## 2. Deterministic Unit Converter (`backend/app/services/unit_converter.py`)
- **Mass** -> canonical `kg` (`g`, `gm`, `gram`, `grams`, `گرام`, `kg`, `kilo`, `kilogram`, `کلو`, `کلوگرام`).
- **Volume** -> canonical `L` (`ml`, `milliliter`, `ملی لیٹر`, `l`, `ltr`, `liter`, `litre`, `لیٹر`).
- **Count** -> canonical `unit` (`pc`, `pcs`, `piece`, `unit`, `egg`, `عدد`, `dozen`, `darjan`, `درجن`).
- Rejects cross-dimension conversions (`kg` <-> `L`, `unit` <-> `kg`), zero/negative quantities, and vague units (`packet`, `bag`, `bottle`, `carton`).

## 3. Product Matching Engine (`backend/app/services/product_matcher.py`)
Matching priority:
1. Verified barcode match (`EXACT_VARIANT`)
2. Exact verified brand + variant + quantity match (`EXACT_VARIANT`)
3. Exact canonical name & specification match (`COMPARABLE_COMMODITY`)
4. Verified multilingual alias match (English, Urdu, Roman Urdu)
5. Deterministic normalized-name match
6. RapidFuzz `WRatio` candidate retrieval (`POSSIBLE_MATCH` — text similarity is never presented as a calibrated probability)
7. User confirmation

Conflict guards prevent silent merging of fresh vs. powdered milk, cooking oil vs. ghee, basmati vs. IRRI/broken rice, chakki vs. fine maida flour, or mismatched brands (`INCOMPATIBLE`).
