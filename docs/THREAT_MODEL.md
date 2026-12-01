# Rashan360 AI — Threat Model (Phase 13)

**Date**: 2026-12-01  
**Architecture**: React 19 PWA (`http://127.0.0.1:5173`) → FastAPI REST & ADK Backend (`http://127.0.0.1:8001`) → SQLite (`backend/rashan360.db`) + External Google Gemini API (`google-genai` / `google-adk`).

---

## 1. Protected Assets
1. **Household Financial Data**: Salary-cycle budgets, opening spend, confirmed purchases, pantry state, and adaptive revision plans.
2. **Private Receipts & Kiryana Quotations**: Uploaded receipt images, OCR line items, and household-specific local shop prices.
3. **Authentic Market Benchmarks**: `2,880` PBS SPI observations and `42` Avenzo retailer observations (must never be overwritten by synthetic/demo data).
4. **Backend Credentials**: `GEMINI_API_KEY` in `backend/.env`.

## 2. Trust Boundaries
| Boundary | Untrusted Input | Enforcement Control |
|---|---|---|
| Browser → FastAPI API | Cookies, JSON bodies, query params, multipart uploads | Pydantic v2 validation, HttpOnly session cookie + `X-CSRF-Token`, strict MIME/magic-byte upload checks |
| Service Worker Cache → Browser | Offline cached responses | `NetworkOnly` for all private household/receipt/assistant/analytics/kiryana/budget/compare routes; `Cache-Control: no-store, private` |
| Uploaded Receipt / User Text → Gemini / ADK | Prompt injection in chat or receipt text | Deterministic integer-paisa math outside LLM, 35 read/propose-only typed tools, mandatory human confirmation for writes |
| Demo Mode → Authentic DB | Demo seed toggles | Strict isolation (`0` demo rows in `rashan360.db`), separate demo labeling |

## 3. Top Risks, Mitigations & Residual Risks
| Threat | Mitigation Implemented | Residual Risk / Production Action |
|---|---|---|
| **Credential Leakage** | `.gitignore` blocks `.env` & `.db`; verified 0 hits in 327 tracked files, `dist/`, and full `git log --all -p` | Use platform secret manager in cloud deployment |
| **Double Deduction under Concurrency** | `UNIQUE(household_id, idempotency_key)` + `IntegrityError` rollback/idempotent return in `household.py` | Safe for single-worker SQLite; migrate to PostgreSQL for multi-replica scale |
| **Private Data Cached on Shared Device** | All 16 private API prefixes return `no-store, private` and are `NetworkOnly` in Workbox | Enforce HTTPS (`Secure` cookie flag) in production |
| **LLM Arithmetic Hallucination** | All totals, subtotals, tax checks, and budget math computed in Python integer paisa / `Decimal` | Preserve strict separation between LLM explanation and deterministic calculators |
| **Prompt Injection / Unauthorized Tool Use** | No shell/FS/SQL/auto-approve tools; human approval gates required for state mutations | Continue adversarial red-teaming when adding new ADK tools |
| **Gemini Quota Exhaustion (`429`)** | Bounded requests, controlled error mapping, deterministic core workflows remain usable | Add per-IP/per-session rate limiting at reverse proxy in public deployment |
