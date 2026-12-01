# Rashan360 AI — Free-Tier Memory, Startup & Render Free Deployment Guide

**Date**: 2026-12-01  
**Target**: Render Free Web Service (`512 MB` RAM, `0.1` CPU, `750` hrs/mo, ephemeral storage, `15 min` idle spin-down, public HTTPS).  
**Blueprint**: [render.yaml](../render.yaml) | **Dockerfile**: [Dockerfile](../Dockerfile)

---

## 1. Local Windows Process Memory Profile (`scratch/measure_memory.py`)
*Note: Measured on Windows 11 (`WorkingSet64` / `PeakWorkingSet64`); actual Linux container RSS under `512 MB / 0.1 CPU` is verified separately in GitHub Actions (`docker-runtime-512mb-test`).*

| Lifecycle Stage | Working Set (RSS) | Peak Working Set | Notes |
| :--- | ---: | ---: | :--- |
| Python 3.12 Start | `13.14 MB` | `13.14 MB` | Baseline interpreter |
| FastAPI + SQLAlchemy + Alembic Startup | `117.44 MB` | `117.44 MB` | `5.97 s` cold import |
| `GET /api/v1/health/ready` | `121.59 MB` | `121.59 MB` | SQLite connectivity + revision check |
| `GET /api/v1/prices/latest?city_id=lahore` | `126.05 MB` | `126.05 MB` | Authentic PBS query |
| `GET /api/v1/analytics/market/trends` | `126.12 MB` | `126.12 MB` | Historical SPI analytics |
| `POST /api/v1/compare` (MartCompare) | `126.80 MB` | `126.80 MB` | Deterministic basket optimizer |

- **Dependency Leanliness**: Zero `pandas`, `numpy`, or `scipy` in `backend/requirements.txt`; `pip-audit` reports **0 known vulnerabilities** (`pytest==9.2.0`).
- **Peak Windows RSS (`126.80 MB`)** is well under the `400 MB` safety target and `512 MB` Render Free ceiling.

## 2. Public Buildathon Demo Safeguards (`PUBLIC_BUILDATHON_DEMO=true`)
- **Bilingual Banner**: Prominent EN/UR notice warns judges to use fictional data only and that Render Free ephemeral storage resets on service restart, paired with one-click **"Try Sample Household"**.
- **Synthetic Sample Assets**: 4 clearly labeled non-sensitive PNG samples in `frontend/public/samples/` (`sample_printed_receipt.png`, `sample_overcharge_receipt.png`, `sample_shelf_tag.png`, `sample_kiryana_quotation.png`).
- **Privacy Guard**: When `PUBLIC_BUILDATHON_DEMO=true`, external AI image extraction rejects non-sample uploads (`HTTP 403 demo_privacy_restriction`) unless flagged as a built-in synthetic sample (`X-Synthetic-Sample: true`).
- **Global Free-Tier AI Protection**: Per-session (`10/min`), per-IP (`20/min`), global per-minute (`45/min`), and global daily (`300/day`) sliding-window limits return `HTTP 429` + `Retry-After` so anonymous sessions cannot exhaust shared Gemini quota by rotating cookies.
- **Emergency AI Kill Switch**: Set `GEMINI_ENABLED=false` and `ADK_ENABLED=false` in Render Dashboard to disable live AI instantly while keeping all deterministic features working.

## 3. Exact Render Dashboard Environment Variables
| Variable | Value | Purpose | Sensitive? |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | `production` | Enables `Secure` cookies, HSTS, disables `/api/docs` | No |
| `APP_VERSION` | `0.1.0-buildathon` | Buildathon release identifier | No |
| `SERVE_FRONTEND_DIST` | `true` | Single-origin React PWA served by FastAPI | No |
| `FRONTEND_DIST_DIR` | `/app/frontend/dist` | Compiled Vite PWA output inside container | No |
| `DATABASE_URL` | `sqlite:////data/rashan360.db` | Writable non-root SQLite path (ephemeral on Render Free) | No |
| `TRUST_PROXY_HEADERS` | `true` | Trusts Render TLS/proxy forwarding headers | No |
| `HSTS_ENABLED` | `true` | Enables `Strict-Transport-Security` | No |
| `PUBLIC_BUILDATHON_DEMO` | `true` | Enables bilingual demo notice & synthetic-only receipt policy | No |
| `GEMINI_ENABLED` / `ADK_ENABLED` | `true` | Enables live Gemini/ADK (set `false` for kill switch) | No |
| `GEMINI_MODEL` / `ADK_MODEL` | `gemini-3.5-flash-lite` | Verified active model | No |
| `GEMINI_API_KEY` | *(enter in Render Dashboard)* | Server-side Gemini API key (`sync: false`) | **YES** |
