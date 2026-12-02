# Rashan360 AI — Public Buildathon Demo Verification Report

**Date**: 2026-12-02  
**Public HTTPS URL**: `https://memorial-cambridge-societies-enrolled.trycloudflare.com`  
**Tunnel**: Cloudflare Quick Tunnel (`cloudflared 2026.11.2`) → isolated loopback `http://127.0.0.1:8080` (`demo_public.db`).  
**GitHub Publication**: None (intentionally withheld per owner decision).

---

## 1. Public Core, Data & Security Results (`scratch/verify_public_demo.py`)
- **Health & Mode**: `/api/v1/health/ready` → `ready`, `ai_status: configured`, `migration_revision: b1101_phase11_analytics`; `/api/v1/version` → `environment: production`, `public_buildathon_demo: true`.
- **Authentic Public Data (Zero Private Dev Rows)**: `2,880` PBS SPI observations, `42` Avenzo Lahore observations, `17` verified PBS cities; `0` private households, sessions, receipts, quotations, or purchases copied from developer DB.
- **Routing & PWA Assets**: All 8 React routes `200`, `/manifest.webmanifest`, `/sw.js`, `/icons/icon-192.png`, `/icons/icon-512.png`, and all 4 synthetic samples `200`; `/api/docs` disabled (`404`); unknown `/api/v1/*` returns JSON `404`.
- **Security**: `Secure` + `HttpOnly` + `SameSite=lax` cookies over HTTPS, `Content-Security-Policy`, `Strict-Transport-Security`, `Cache-Control: no-store, private` on private APIs, CSRF `403`, **spoofed-filename PNG renamed to `sample_printed_receipt.png` with spoofed `X-Synthetic-Sample: true` header rejected with `HTTP 403 demo_privacy_restriction`**.
- **Conservative Free-Tier AI Limits**: `6/min` per session, `12/min` per IP, `20/min` global, `150/day` global (in-memory sliding windows; reset on server restart).

## 2. Live Gemini & Google ADK Verification Over Public HTTPS
1. **Roman Urdu Budget Query** (`6,619 ms`, `HTTP 200`): Accurately grounded via ADK budget tool — reported exact **`2,910.00 PKR`** remaining (`25,000.00` allocated, `3,590.00` confirmed purchase).
2. **Native Urdu PBS Market Query** (`3,933 ms`, `HTTP 200`): Accurately grounded via ADK PBS tool — reported Lahore White Sugar PBS Weekly SPI benchmark (`2026-11-26`, average **`144.03 PKR/kg`**).
3. **Approved Synthetic Receipt Extraction** (`8,701 ms`, `HTTP 200`): Verified SHA-256 sample `sample_overcharge_receipt.png` extracted **`4` items** via `gemini-3.5-flash-lite` with `review_required: true`.
4. **Adaptive Status**: `/api/v1/adaptive/status` → `HTTP 200`; proposals require explicit human approval.

## 3. Financial Integrity & Cross-Session Isolation Over Public HTTPS
- Budget `PKR 25,000` / opening `18,500` → remaining `6,500.00 PKR`.
- Plan generation + approval (`reserve: PKR 500`) → **zero deduction** (`6,500.00 PKR` unchanged).
- Confirmed synthetic purchase `PKR 3,590` → exact deduction to **`2,910.00 PKR`**.
- Replayed identical `idempotency_key` → `duplicate_prevented: true`, balance remained `2,910.00 PKR`.
- Independent Session B → brand-new household ID, `GET /api/v1/budget` = `null`, `GET /api/v1/purchases` = `[]` (complete isolation).

## 4. Public Adaptive Agent Workflow (`scratch/verify_public_adaptive.py`)
- Created isolated synthetic household (`PKR 25,000` / `18,500` → `6,500.00`), generated & confirmed Rashan Rescue plan (`plan_id=8ed8fea2`, `active_ver=1`, **zero budget deduction**).
- Triggered simulated budget shock (`-PKR 4,000` adjustment → remaining `2,500.00 PKR`).
- Verified `processing_mode: durable_sqlite_outbox_post_commit`, `3` household events recorded, `active_ver` remained unchanged (`1`), and `0` automatic purchases occurred.
- Live Google ADK explanation (`5,977 ms`, `HTTP 200`): grounded exact figures (`PKR 25,000.00` allocated, `-PKR 4,000.00` adjustment, `PKR 18,500.00` opening, `PKR 2,500.00` remaining) and kept active plan unchanged without auto-approval.

## 5. Final Mobile Polish, 16-Scan Accessibility & Public PWA Audit
- **Root-Cause Fixes Applied (No Blanket `overflow-x: hidden`)**:
  - `frontend/src/layouts/AppShell.tsx` & `frontend/src/components/shared/Selectors.tsx`: Responsive wrapping header, compact `w-24 sm:w-32` city select, `min-w-0`, hidden pin icon below `sm` — eliminated `418px` header overflow on all 8 routes (`+98px → 0px` at `320px`, `+58px → 0px` at `360px`, `+28px → 0px` at `390px`).
  - `frontend/src/pages/AssistantPage.tsx`: Added `min-w-0` on composer `<input>` and `shrink-0` on Send button — eliminated `+21px` overflow on `/assistant` at `320px`.
- **16/16 EN + UR `@axe-core/playwright` Scans on Public HTTPS URL**: **`0` Critical, `0` Serious, `0` Moderate, `0` Minor** across all 16 scans.
- **Public HTTPS PWA**: `isSecureContext: true`, `swRegistered: true`, `swState: "activated"`, `publicCached: 2`, **`privateCached: 0`**.
- **Final Screenshots**: Captured at `390px`, `430px`, and `1440px` in `scratch/final_buildathon_screenshots/`.
- **Physical Android/iOS Device Testing**: **`NOT TESTED`** (awaits owner physical smartphone check).

