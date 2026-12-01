# Receipt, Shelf-Label & Kiryana Quotation Extraction (`Phase 8`)

## Supported Document Types
- **Printed Receipts** (`POST /api/v1/haqcheck/extract`)
- **Handwritten Pakistani Bills** (English, Urdu, Roman Urdu, Urdu/Arabic numerals, informal units)
- **Supermarket Shelf-Price Labels** (`POST /api/v1/haqcheck/shelf/extract`)
- **Kiryana Connect Quotations / Shop Price Boards / User-Authorized Screenshots** (`POST /api/v1/quotations/extract-image`)

## Upload Security (`upload_validator.py`)
- Allowed formats: **JPEG, PNG, WEBP** (`max 10 MB`).
- **PDF receipts are explicitly deferred** (`HTTP 415 PDF_DEFERRED`) until secure PDF rasterization is scoped.
- Validates actual magic bytes, MIME consistency, Pillow decode & verify, dimension limits (`8000x8000`), and decompression-bomb pixel cap (`25 MP`).
- Rejects executables (`MZ`, `ELF`), HTML, SVG/XML, ZIP/RAR/GZIP archives, malformed images, and oversized uploads.
- Strips EXIF/ICC metadata via clean pixel re-encoding, uses random temporary filenames, and deletes temporary files unconditionally in a `finally` block.

## Structured Validation & Prompt-Injection Defense
- Version-controlled prompts (`haqcheck-extraction-v1.0.0`) instruct Gemini to treat all document text, stamps, and QR codes strictly as untrusted data.
- Strict Pydantic v2 schemas (`extra="forbid"`) reject NaN, Infinity, negative prices/quantities, unsupported currencies, and excessive item counts (`>100`).
- Regex-based PII redaction scrubs CNICs, card numbers, Pakistani mobile numbers, and emails from extracted text.
- Every extracted item has `review_required=true` and is matched via `ProductNormalizer` + `ProductMatcher` without auto-confirming fuzzy matches.
