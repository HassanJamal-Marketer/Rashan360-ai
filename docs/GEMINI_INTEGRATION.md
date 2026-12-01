# Gemini Multimodal Integration (`Phase 8`)

## SDK & Model Configuration
- **Official SDK**: `google-genai==3.6.1` (pinned in `backend/requirements.txt`; never uses deprecated `google-generativeai`).
- **API Surface**: Modern `client.interactions.create(...)` with multimodal base64 image input blocks and JSON Schema `response_format` (stripped of FSM-exploding length/bound constraints before sending to Gemini, while strict Pydantic v2 validation enforces all bounds locally).
- **Environment Variables** (backend-only, stored exclusively in git-ignored `backend/.env`):
  - `GEMINI_ENABLED=true`
  - `GEMINI_API_KEY` (never exposed to `VITE_*`, frontend code, API responses, logs, screenshots, or Git)
  - `GEMINI_MODEL=gemini-3.5-flash-lite` (primary low-cost / free-tier-appropriate multimodal model; 1M context)
  - `GEMINI_FALLBACK_MODEL=gemini-3.1-flash-lite` (automatic fallback ONLY on transient `503`/`429` availability errors)
- **Non-Sensitive Status Endpoint**: `GET /api/v1/ai/status` reports `NOT_CONFIGURED`, `DISABLED`, `CONFIGURED_NOT_VERIFIED`, `AVAILABLE`, `QUOTA_EXCEEDED`, `TEMPORARILY_UNAVAILABLE`, or `MODEL_UNAVAILABLE` without making a billable API call on every health check.

## Cost, Rate & Resource Guardrails
- `ai_max_file_size_bytes`: `10 MB`
- `ai_max_images_per_request`: `1`
- `ai_max_extracted_items`: `100`
- `ai_max_output_tokens`: `4096`
- `ai_request_timeout_seconds`: `45s`
- `ai_max_concurrent_requests`: `3` (semaphore-bounded)
- `ai_rate_limit_per_minute`: `15` per household session
- `ai_max_retries`: `1` (never retries indefinitely, never switches automatically to a paid model)
- **Manual Fallback**: Full manual receipt and Kiryana quotation entry remain available whenever Gemini is disabled, unconfigured, or quota-limited.

## Genuine Live Verification Evidence (2026-12-01)
1. **Synthetic Printed Receipt (`gemini-3.5-flash-lite`)**:
   - Latency: `5,535 ms` | Usage: `1,636` input tokens, `974` output tokens (`2,610` total).
   - Validated against `ExtractedReceiptDocument` with `review_required=true` on all 4 items.
   - Human-review findings: `merchant_name` included `"Merchant "` label prefix; items 2–4 placed pack size in `package_quantity` and `"1 pack"` in `purchase_quantity` — demonstrating why mandatory Step 2 human review precedes deterministic auditing.
2. **Synthetic Handwritten Roman Urdu Bill (`gemini-3.5-flash-lite`)**:
   - Latency: `5,535 ms` | Usage: `1,638` input tokens, `892` output tokens (`2,530` total).
   - Correctly preserved `currency: null` (flagged in `unreadable_fields`) and marked all 4 Roman Urdu lines (`Cheeni 2kg 340`, `Aata 10kg 1250`, `Oil 3L 1650`, `Cheeni 2kg 170`) as `price_basis: "AMBIGUOUS"` with `review_required=true`.
