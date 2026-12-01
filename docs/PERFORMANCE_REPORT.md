# Rashan360 AI — Performance & Load Audit Report (Phase 13)

**Date**: 2026-12-01  
**Target**: Localhost FastAPI + SQLite (`http://127.0.0.1:8001`) and Vite Production Build (`frontend/dist/`).

---

## 1. Frontend Bundle & Low-Bandwidth Optimization
- **Entry Bundle Reduction (Phase 12–13)**: Main `index-*.js` reduced from `495.34 kB` → **`283.00 kB`** (`86.43 kB` gzip, **-42.9%**).
- **Route-Level Code Splitting (`React.lazy`)**:
  - `HomePage`: `9.60 kB` (`3.48 kB` gzip)
  - `SettingsPage`: `9.81 kB` (`3.26 kB` gzip)
  - `AssistantPage`: `16.82 kB` (`4.89 kB` gzip)
  - `KiryanaPage`: `21.95 kB` (`6.08 kB` gzip)
  - `ComparePage`: `22.17 kB` (`5.80 kB` gzip)
  - `PricesPage`: `25.87 kB` (`6.11 kB` gzip)
  - `RescuePage`: `28.75 kB` (`7.05 kB` gzip)
  - `HaqCheckPage`: `52.34 kB` (`12.03 kB` gzip)
  - Lazy chart vendor (`vendor-charts`): `473.97 kB` (`135.35 kB` gzip, loaded only on analytics/price chart views)
- **Urdu Typography**: Local/fallback Nastaliq styling avoids blocking initial render on low-bandwidth Pakistani mobile connections.

## 2. Controlled Localhost Load Test (`scratch/phase13_load_test.py`)
Executed against live `http://127.0.0.1:8001` across mixed read endpoints (`/health`, `/api/v1/catalog/cities`, `/api/v1/catalog/products`, `/api/v1/prices/summary`, `/api/v1/analytics/overview`), `180` total requests:

| Concurrent Clients | Total Requests | Success Rate | Median Latency | P95 Latency | Max Latency | Errors |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5 | 100.0% | 67.99 ms | 346.20 ms | 346.20 ms | 0 |
| 5 | 25 | 100.0% | 47.92 ms | 91.00 ms | 96.40 ms | 0 |
| 10 | 50 | 100.0% | 133.19 ms | 223.36 ms | 254.68 ms | 0 |
| 20 | 100 | 100.0% | 283.68 ms | 820.76 ms | 909.22 ms | 0 |

## 3. Concurrent Write Safety (SQLite)
- Tested 4 simultaneous threads submitting `POST /api/v1/purchases` with identical `idempotency_key` (`PKR 3,590` against `PKR 6,500` remaining).
- Result: Single atomic deduction (`6500.00 → 2910.00`), zero double-deduction, zero unhandled `IntegrityError` after Phase 13 fix in `backend/app/api/v1/household.py`, and `HTTP 409` on conflicting payload amount.
