# Rashan360 AI — Kiryana Connect User & Technical Guide

## Privacy-First Design
- All local shop labels (`private_shop_labels`), quotations (`quotations`), quotation items (`quotation_items`), and derived `USER_REPORTED_QUOTATION` observations are strictly scoped to the user's `household_id` session.
- Public endpoints (`/api/v1/retail-prices`, `/api/v1/prices/latest`) strictly exclude private household quotations.
- Optional anonymized sharing consent defaults to **OFF** (`private`) and records preference only — **nothing is crowdsourced or published during Phase 5**.
- Uploaded price-board or handwritten quotation images use temporary in-memory `URL.createObjectURL` previews (revoked on unmount), are never stored in `localStorage`, and are never transmitted externally until Phase 8/9 Gemini integration.

## Workflow States
`draft` -> `review_required` (when any item has `UNKNOWN` price basis or unconfirmed mapping) -> `confirmed` (creates private `USER_REPORTED_QUOTATION` observations and `QUOTATION_CONFIRMED` event) -> `expired` / `archived`.

## Supported Input Methods
1. **Manual Entry** (fully functional).
2. **Pasted Quotation Text** (`POST /api/v1/quotations/parse-text`) — deterministic Roman Urdu / English parser; never connects to a user's WhatsApp account.
3. **Shop Price Board Photo** & **Handwritten / WhatsApp Image** — safe local preview + manual entry review (honest Phase 8/9 pending OCR disclosure).
