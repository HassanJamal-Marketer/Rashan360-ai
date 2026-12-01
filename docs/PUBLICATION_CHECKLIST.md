# Rashan360 AI — Publication, Release, Security & Smoke Test Summary (Phase 14)

## 1. Publication Checklist (`v0.1.0-buildathon`)
- [x] Zero secrets in tracked files, `frontend/dist/`, or full Git history (`git log --all -p`).
- [x] Zero `.env`, `.db`, `.sqlite`, or `backups/` tracked in Git.
- [x] Zero raw third-party PBS or retailer downloaded files redistributed in Git (`data/` contains only `.gitkeep` and `data/templates/retailer_catalogue_template.csv`).
- [x] `pip-audit`: **0 known vulnerabilities** across all Python packages.
- [x] `npm audit --omit=dev`: **0 vulnerabilities** in production frontend dependencies.
- [x] All 16 EN+UR `@axe-core/playwright` route scans: **0 Critical, 0 Serious, 0 Moderate, 0 Minor**.
- [x] Bounded live ADK indirect prompt-injection test: **PASS** (key not leaked, zero unauthorized purchases).
- [ ] **AWAITING OWNER APPROVAL**: Repository creation (`rashan360-ai`), visibility (Public), License selection (`MIT` / `Apache-2.0` / All Rights Reserved), `git push`, and Cloud Hosting provisioning.

## 2. Production Security Verification
- `APP_ENV=production`: `Secure`, `HttpOnly`, `SameSite=Lax` cookies; `Strict-Transport-Security`; `Content-Security-Policy`; `/api/docs` & `/api/redoc` disabled (`404`).
- Server-side per-session & per-IP AI rate limiting (`HTTP 429` + `Retry-After`) protecting ADK assistant and Gemini receipt extraction.
- Emergency AI kill switch: set `GEMINI_ENABLED=false` and `ADK_ENABLED=false` to disable live AI instantly while keeping deterministic budgeting, receipt math, Kiryana Connect, MartCompare, and PricePulse operational.

## 3. Physical Mobile PWA Installation Guide (For Owner Testing After Public HTTPS Deploy)
- **Android (Chrome)**: Open the deployed HTTPS URL → tap browser menu → **Install app** / **Add to Home screen** → launch from home screen → test English & Urdu RTL, receipt camera input, and offline public PBS prices (disconnect network, reload, confirm private mutations are blocked).
- **iOS (Safari)**: Open the deployed HTTPS URL → tap **Share** → **Add to Home Screen** → launch and verify offline shell & public PBS prices.
- **Status**: **`NOT TESTED`** (awaits public HTTPS deployment and physical device check).
