# Rashan360 AI — Test Report

## Phase 1 Verification Summary (2026-11-30)

| Suite / Check | Passed | Failed | Skipped | Status |
| :--- | :---: | :---: | :---: | :--- |
| Backend Pytest (`backend/tests/test_phase1_foundation.py`) | 5 | 0 | 0 | PASS |
| Frontend TypeScript (`npm run typecheck`) | 1 | 0 | 0 | PASS |
| Frontend Vitest (`frontend/tests/App.test.tsx`) | 4 | 0 | 0 | PASS |
| Frontend Production Build (`npm run build`) | 1 | 0 | 0 | PASS |
| Alembic Migration (`alembic upgrade head`) | 1 | 0 | 0 | PASS |
| Live HTTP + Vite Proxy Verification (`/api/v1/health`, `/api/v1/version`) | 4 | 0 | 0 | PASS |
| Automated Browser Verification (Chrome DevTools) | 0 | 0 | 1 | BLOCKED (Chrome remote debugging unavailable) |

## Backend Pytest Details
- Command: `.\.venv\Scripts\pytest.exe -v` (in `backend/`)
- Result: `5 passed, 1 warning in 7.16s`
  - `test_health_endpoint` — PASSED
  - `test_version_endpoint` — PASSED
  - `test_database_connectivity` — PASSED
  - `test_configuration_defaults_without_gemini_key` — PASSED
  - `test_unknown_route_returns_standard_error` — PASSED

## Frontend Vitest & Build Details
- Command: `npm run typecheck && npm test && npm run build` (in `frontend/`)
- TypeScript (`tsc --noEmit`): PASS (0 errors)
- Vitest (`vitest run`): `4 passed (4)` in `7.82s`
  - `renders application shell and home view` — PASSED
  - `navigates across all eight routes` — PASSED
  - `displays live backend health and version responses` — PASSED
  - `renders an explicit error alert when backend API fails` — PASSED
- Production Build (`vite build`): PASS (`dist/index.html`, `dist/assets/index-*.css`, `dist/assets/index-*.js` built in 3.78s)

## Live API & Proxy Evidence
- `GET http://127.0.0.1:8000/api/v1/health` -> `200 OK`:
  `{"status":"ok","service":"Rashan360 AI","database":{"status":"connected","dialect":"sqlite"},"timestamp":"2026-11-30T08:54:14.632291+00:00"}`
- `GET http://127.0.0.1:8000/api/v1/version` -> `200 OK`:
  `{"app_name":"Rashan360 AI","version":"0.1.0","environment":"development"}`
- `GET http://127.0.0.1:5173/api/v1/health` (via Vite proxy) -> `200 OK`:
  `{"status":"ok","service":"Rashan360 AI","database":{"status":"connected","dialect":"sqlite"},"timestamp":"2026-11-30T08:54:14.727658+00:00"}`
- `GET http://127.0.0.1:5173/api/v1/version` (via Vite proxy) -> `200 OK`:
  `{"app_name":"Rashan360 AI","version":"0.1.0","environment":"development"}`

## Browser Verification Limitation
- Antigravity's browser subagent failed to connect to Chrome: `Could not find DevToolsActivePort for chrome at C:\Users\Hassa\AppData\Local\Google\Chrome\User Data\DevToolsActivePort (ENOENT)`.
- Manual verification steps: start backend and frontend (see `README.md`), open `http://127.0.0.1:5173` in Chrome, confirm live health/version cards, visit all 8 routes, inspect DevTools Console and Network tabs for zero errors, and toggle Chrome Device Toolbar (`390x844`) to check mobile layout.

## Independent QA Audit Addendum (2026-11-30)
- Re-verified all 12 documentation files and `PROJECT_SPEC.md` coverage (all 6 modules, salary-cycle budgeting, three-layer receipt audit, adaptive replanning).
- Re-executed backend Pytest (`5 passed, 0 failed, 0 skipped` in `1.12s`) and Alembic (`0001_phase1_baseline (head)`).
- Re-executed frontend `npm run typecheck` (`0 errors`), `npm test` (`4 passed, 0 failed, 0 skipped` in `6.37s`), and `npm run build` (`dist/` built in `2.24s`).
- Verified live HTTP responses:
  - `GET http://127.0.0.1:8000/api/v1/health` -> `200`
  - `GET http://127.0.0.1:8000/api/v1/version` -> `200`
  - `GET http://127.0.0.1:8000/api/v1/qa-unknown-route` -> `404` (`{"error":{"code":"not_found","message":"Route '/api/v1/qa-unknown-route' not found."}}`)
  - `OPTIONS http://127.0.0.1:8000/api/v1/health` (`Origin: http://127.0.0.1:5173`) -> `Access-Control-Allow-Origin: http://127.0.0.1:5173`
  - `OPTIONS http://127.0.0.1:8000/api/v1/health` (`Origin: https://evil.example`) -> `400` (rejected)
  - `GET http://127.0.0.1:5173/api/v1/health` (Vite proxy) -> `200`
- Security scan: `0` frontend secret hits; `.gitignore` verified via `git check-ignore -v` on `.env`, `.db`, `.venv`, `node_modules`, `dist`, `uploads/`, `receipts/`, `*.log`.
- Live Chrome browser audit remained blocked by `DevToolsActivePort` ENOENT. Total automated unit/integration tests executed: **9** (9 passed, 0 failed, 0 skipped).

## Phase 2 Verification Summary (2026-11-30)

| Suite / Check | Passed | Failed | Skipped | Status |
| :--- | :---: | :---: | :---: | :--- |
| Frontend TypeScript (`npm run typecheck`) | 1 | 0 | 0 | PASS |
| Frontend ESLint (`npm run lint`) | 1 | 0 | 0 | PASS (0 errors, 4 Fast Refresh warnings) |
| Frontend Vitest (`tests/finance.test.ts` + `tests/App.test.tsx`) | 15 | 0 | 0 | PASS |
| Frontend Production Build (`npm run build`) | 1 | 0 | 0 | PASS (`dist/` built in 22.44s) |
| Backend Pytest Regression (`backend/tests/test_phase1_foundation.py`) | 5 | 0 | 0 | PASS (1.63s) |
| Automated Browser & Responsive Audit (320px–1440px, Screenshots) | 0 | 0 | 1 | BLOCKED (`DevToolsActivePort` ENOENT) |

### Phase 2 Independent QA Audit Fix & Retest (2026-11-30)
- **Defect Caught**: `RescuePage.tsx` initialized local state from `effectivePrefs` and `DEMO_PANTRY`/`DEMO_REQUIREMENTS` on mount, causing synthetic Demo Mode values to persist if Demo Mode was toggled OFF while `/rescue` remained mounted, and risking overwriting personal drafts on save.
- **Fix Applied**: Derived `activeCityId`, `activeHouseholdSize`, `activeTotalBudget`, `activeAlreadySpent`, `activeResetDate`, `activePantry`, and `activeRequirements` from `demoMode ? DEMO_* : userState`, initialized fallback state strictly from `userPrefs`, and blocked saving personal drafts while Demo Mode is active.
- **Retest**: Added regression tests for overspending, non-finite currency inputs, and toggling Demo Mode OFF on `/rescue`. Total automated tests: **20 passed, 0 failed, 0 skipped** (15 Vitest + 5 Pytest).

## Phase 3 Verification Summary (2026-11-30)

| Suite / Check | Passed | Failed | Skipped | Status |
| :--- | :---: | :---: | :---: | :--- |
| Backend Pytest (`test_phase1_foundation.py`, `test_phase3_database.py`, `test_phase3_engines.py`, `test_phase3_api_security.py`, `test_phase3_qa_audit.py`) | 16 | 0 | 0 | PASS (14.85s) |
| Alembic Migration (`0001_phase1_baseline` -> `a305b0b34115_phase3_core_schema`) | 1 | 0 | 0 | PASS |
| Idempotent Seed (`scripts/seed_db.py` x2) | 2 | 0 | 0 | PASS (0 duplicates) |
| Frontend TypeScript (`npm run typecheck`) | 1 | 0 | 0 | PASS (0 errors) |
| Frontend ESLint (`npm run lint`) | 1 | 0 | 0 | PASS (0 errors, 0 warnings) |
| Frontend Vitest (`tests/finance.test.ts` + `tests/App.test.tsx`) | 15 | 0 | 0 | PASS (13.92s) |
| Frontend Production Build (`npm run build`) | 1 | 0 | 0 | PASS (0 warnings, 6.41s) |
| Automated Chrome Browser Verification | 0 | 0 | 1 | BLOCKED (`DevToolsActivePort` ENOENT) |

### Phase 3 Independent QA Audit Addendum (2026-11-30)
- Added [test_phase3_qa_audit.py](file:///E:/Rashan360/backend/tests/test_phase3_qa_audit.py) verifying the exact PKR `25,000 -> 6,500 -> 5,000 (idempotent) -> 7,000 (+2,000 adj) -> 7,000 (3,000 proposed plan excluded)` financial chain, all 7 multilingual normalization cases, `REQUIREMENT_UPDATED` events, transaction rollback leaving zero orphan events, approved `ShoppingPlanVersion` immutability (`uq_plan_version_num`), zero fabricated seeded prices, and two-session isolation across shopping plans and requirements. Total automated tests: **31 passed, 0 failed, 0 skipped**.

## Phase 4 Verification Summary (2026-11-30)

| Suite / Check | Passed | Failed | Skipped | Status |
| :--- | :---: | :---: | :---: | :--- |
| Backend Pytest (Phases 1, 3, 4 — including `test_phase4_ingestion_and_api.py`) | 21 | 0 | 0 | PASS (15.24s) |
| Frontend TypeScript (`npm run typecheck`) | 1 | 0 | 0 | PASS (0 errors) |
| Frontend ESLint (`npm run lint`) | 1 | 0 | 0 | PASS (0 errors, 0 warnings) |
| Frontend Vitest (`tests/finance.test.ts` + `tests/App.test.tsx`) | 15 | 0 | 0 | PASS (7.41s) |
| Frontend Production Build (`npm run build`) | 1 | 0 | 0 | PASS (0 warnings, 5.32s) |
| Authentic PBS Excel-to-DB Quality Audit (12 observations across 5 cities & 3 weeks) | 12 | 0 | 0 | PASS (12/12 exact matches) |
| Automated Chrome Browser Verification (Live PricePulse & Home UI) | 0 | 0 | 1 | NOT TESTED (BLOCKED: `DevToolsActivePort` ENOENT) |

### Phase 4 Independent QA Audit Addendum (2026-11-30)
- **Defect Caught & Fixed**: `backend/app/ingestion/pbs/pipeline.py` previously did not persist an `IngestionRun(status="failed")` record when `parse_file()` raised `PBSParseError` or a DB transaction rolled back. Fixed `pipeline.py` to commit a clean `IngestionRun(status="failed", error_summary=...)` record after rollback/parse failure, and added `test_freshness_states_and_failed_ingestion_recording` in `backend/tests/test_phase4_ingestion_and_api.py`.
- Independently verified all 3 SHA-256 `source_documents` hashes match raw `.xlsx` files on disk (`sha_match=True`).
- Independently verified 12 raw Excel cells across 5 cities (`Lahore`, `Islamabad`, `Sargodha`, `Karachi`, `Quetta`) and 3 weeks (`2026-11-12`, `2026-11-19`, `2026-11-26`) against SQLite `price_observations` (12/12 exact matches).
- Verified synthetic normalization arithmetic (`2400/20kg = 120.0000`, `300/12 = 25.0000`, `2500/5L = 500.0000`), dry-run DB invariance (`2,880 == 2,880`), and failure preservation on an isolated DB copy (broken workbook rejected with `PBSParseError`, all `2,880` valid observations preserved, `IngestionRun(status="failed")` persisted).
- Verified OpenAPI surface (`34` paths, `0` unrestricted download/refresh/admin endpoints) and full regression (**36/36 automated tests passed**, `0` TS errors, `0` ESLint errors/warnings, `0` Vite build warnings).
- Live Chrome browser walkthrough attempted against live `127.0.0.1:8000` + `127.0.0.1:5173` servers; blocked by `DevToolsActivePort` ENOENT (`NOT TESTED`).

## Phase 5 Verification Summary (2026-11-30)

| Suite / Check | Passed | Failed | Skipped | Status |
| :--- | :---: | :---: | :---: | :--- |
| Backend Pytest (Phases 1, 3, 4, 5 — including `test_phase5_retailers_and_kiryana.py`) | 26 | 0 | 0 | PASS |
| Alembic Migrations (`a305b0b34115 -> b501_phase5_retailers_quotations -> b502_phase5_event_types`) | 2 | 0 | 0 | PASS (2,880 PBS obs preserved) |
| Live Avenzo Lahore Import (`python -m app.ingestion.retailers.refresh`) | 42 obs | 0 | 0 | PASS (8 rejected, 5 unmapped review) |
| Live Source-to-DB Cross-Check (`docs/RETAILER_VERIFICATION_REPORT.md`) | 10 | 0 | 0 | PASS (10/10 exact matches) |
| Frontend TypeScript (`npm run typecheck`) | 1 | 0 | 0 | PASS (0 errors) |
| Frontend ESLint (`npm run lint`) | 1 | 0 | 0 | PASS (0 errors, 0 warnings) |
| Frontend Vitest (`tests/finance.test.ts` + `tests/App.test.tsx`) | 15 | 0 | 0 | PASS |
| Frontend Production Build (`npm run build`) | 1 | 0 | 0 | PASS (0 warnings) |
| Automated Chrome Browser Walkthrough (Scenarios A–L) | 0 | 0 | 1 | NOT TESTED (BLOCKED: `DevToolsActivePort` ENOENT) |

## Phase 6 Verification Summary (2026-12-01)

| Suite / Check | Passed | Failed | Skipped | Status |
| :--- | :---: | :---: | :---: | :--- |
| Backend Pytest (Phases 1, 3, 4, 5, 6 — including `test_phase6_martcompare.py`) | 30 | 0 | 0 | PASS |
| Alembic Migration (`b502_phase5_event_types -> b601_phase6_comparisons`) | 1 | 0 | 0 | PASS |
| Independent Exhaustive Enumeration Cross-Check (Mixed Packages & 4-Product Fixture) | 2 | 0 | 0 | PASS (exact match: PKR 510 & PKR 3,500) |
| Frontend TypeScript (`npm run typecheck`) | 1 | 0 | 0 | PASS (0 errors) |
| Frontend ESLint (`npm run lint`) | 1 | 0 | 0 | PASS (0 errors, 0 warnings) |
| Frontend Vitest (`tests/finance.test.ts` + `tests/App.test.tsx`) | 15 | 0 | 0 | PASS |
| Frontend Production Build (`npm run build`) | 1 | 0 | 0 | PASS (0 warnings) |
| Automated Chrome Browser Walkthrough (Scenarios A–M) | 0 | 0 | 1 | NOT TESTED (BLOCKED: `DevToolsActivePort` ENOENT) |

## Phase 7 Verification Summary (2026-12-01)

| Suite / Check | Passed | Failed | Skipped | Status |
| :--- | :---: | :---: | :---: | :--- |
| Backend Pytest (Phases 1, 3–7 — including `test_phase7_rashan_rescue.py`) | 34 | 0 | 0 | PASS |
| Alembic Migration (`b601_phase6_comparisons -> b701_phase7_rashan_rescue`) | 1 | 0 | 0 | PASS (2,880 PBS + 42 Avenzo preserved) |
| Frontend TypeScript (`npm run typecheck`) | 1 | 0 | 0 | PASS (0 errors) |
| Frontend ESLint (`npm run lint`) | 1 | 0 | 0 | PASS (0 errors, 0 warnings) |
| Frontend Vitest (`tests/finance.test.ts` + `tests/App.test.tsx`) | 15 | 0 | 0 | PASS |
| Frontend Production Build (`npm run build`) | 1 | 0 | 0 | PASS (0 warnings) |
| Automated Chrome Browser Walkthrough | 0 | 0 | 1 | NOT TESTED (BLOCKED: `DevToolsActivePort` ENOENT) |

### Phase 7 Independent QA Audit Addendum (2026-12-01)
- **Defect Caught & Fixed**: `POST /api/v1/purchases` in `backend/app/api/v1/household.py` previously returned the existing purchase without checking whether a reused `idempotency_key` carried a conflicting `confirmed_total_minor`. Fixed to return `HTTP 409 Conflict` on conflicting idempotency-key reuse, and added regression assertions for conflicting key reuse, stale proposal version rejection (`409`), partial purchases leaving the approved plan active, and oversized optimization requests (`41` items -> `422`) in `backend/tests/test_phase7_rashan_rescue.py`.
- Verified live app servers on `http://127.0.0.1:8001` & `http://127.0.0.1:5173`, authentic DB counts intact (`2,880` PBS obs + `42` Avenzo obs), and full **49/49** automated test regression (`34` Pytest + `15` Vitest), `0` TS errors, `0` ESLint errors/warnings, `0` Vite build warnings.


---

## Phase 8 Test Run (`2026-12-01`)
- Backend Pytest (`pytest -v`): **44 passed, 0 failed** (37 regression + 7 Phase 8 HaqCheck/Gemini/upload/audit/purchase-linking tests).
- Frontend Vitest (`npm test -- --run`): **15 passed, 0 failed**.
- Frontend static checks: `tsc --noEmit` (0 errors), `npm run lint` (0 errors/warnings), `npm run build` (0 warnings).
- Genuine live Gemini multimodal integration (`gemini-3.5-flash-lite`): **PASS** (printed + handwritten Roman Urdu synthetic bills; see `docs/HAQCHECK_TEST_REPORT.md`).
- Authentic PBS live DB benchmark (`white_sugar`, Lahore, `2026-11-26`): **PASS** (`2,880` PBS + `42` Avenzo observations intact).
- Browser visual verification: **NOT TESTED** (Playwright not installed; Chrome remote debugging disabled).


---

## Phase 9 Test Run (`2026-12-01`)
- Backend Pytest: **47 passed, 0 failed** (including 4-thread concurrent approval lock, replay/expiry/stale/tamper 409, session isolation, CSRF).
- Frontend Vitest: **16 passed, 0 failed** (including `tests/Assistant.test.tsx`).
- Playwright Chromium E2E (`desktop-chromium` + `mobile-chromium`, all 8 routes): **2 passed, 0 failed** (`9.5s`, zero console/5xx errors, 6 screenshots captured).
- Genuine Live Google ADK (`google-adk==2.15.1`, `gemini-3.5-flash-lite`): **5/5 scenarios passed** (`PBS_AUTHENTIC`, `RETAIL_COVERAGE`, `ROMAN_URDU_MULTI_TOOL`, `HAQCHECK_AUDIT`, `PROMPT_INJECTION`).
- Static & Build: `tsc --noEmit` (`0` errors), `eslint` (`0` errors/warnings), `vite build` (`0` warnings).
