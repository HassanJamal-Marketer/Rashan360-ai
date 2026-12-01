<p align="center">
  <img src="frontend/public/favicon.svg" alt="Rashan360 AI Logo" width="72" height="72" />
</p>

<h1 align="center">Rashan360 AI</h1>
<p align="center"><strong>Every Rupee Matters. Every Household Counts.</strong></p>
<p align="center">
  AI-powered household grocery affordability and consumer protection platform for Pakistan, built with <strong>Google Gemini</strong> and <strong>Google ADK</strong> by <em>Team Agents of Change</em>.
</p>

---

## Problem Statement
Pakistani households face volatile weekly staple prices, opaque supermarket versus neighborhood kiryana pricing, and receipt overcharging—especially late in a monthly salary cycle when every rupee counts. Generic chatbots hallucinate math, lack local unit awareness (`kg`, `g`, `L`, `mL`, `dozen`), and cannot safely act on household financial state.

## What Makes Rashan360 Different
Rashan360 AI focuses strictly on five verifiable engineering differentiators:
1. **Salary-Cycle Budget Management (*Rashan Rescue*)**: Fixed-precision integer-paisa and `Decimal` budgeting with protected reserve, pantry deduction, whole-package optimization, and idempotent purchase confirmation.
2. **Three-Layer Receipt Auditing (*HaqCheck 2.0*)**: Deterministic line-item arithmetic audit, shelf-tag verification, and official price benchmark comparison with mandatory human review.
3. **Local Kiryana Digitization (*Kiryana Connect*)**: Private session-scoped digitization of handwritten shop rates and pasted WhatsApp quotations with strict `USER_REPORTED_QUOTATION` provenance.
4. **Adaptive Household Replanning**: Durable SQLite outbox event processing that detects budget or price shocks and proposes explicit human-approved plan revisions.
5. **Genuine Typed AI Tool Integration**: Single root Google ADK agent (`google-adk==2.15.1`, `google-genai==2.34.0`) orchestrating **35 typed tools across 8 groups**, never performing financial arithmetic inside the LLM.

---

## Architecture Overview
- **Frontend**: React 19, TypeScript, Tailwind CSS v4, Vite, `vite-plugin-pwa` (Workbox), Recharts, full English + Urdu (`dir="rtl"`) localization.
- **Backend**: FastAPI, SQLAlchemy 2, Alembic (`b1101_phase11_analytics`), SQLite (`PRAGMA foreign_keys=ON`, `busy_timeout=5000`), RapidFuzz.
- **AI Layer**: Server-side `google-genai` (multimodal receipt/quotation extraction) + `google-adk` (`gemini-3.5-flash-lite`) with per-session & per-IP rate limiting (`HTTP 429`) and deterministic fallback when AI is unavailable.
- **Single-Origin Production Mode**: FastAPI serves the compiled React PWA (`frontend/dist/`) alongside `/api/v1/*` with strict JSON `404` isolation for unknown API routes.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full system design.

---

## Authentic Data Sources & Provenance
Rashan360 explicitly distinguishes all 8 price source types (PBS min/avg/max, official notified max, retailer advertised, user-reported quotation, user-confirmed receipt, synthetic demo) and **never** treats a PBS surveyed average as a legal maximum price.
- **Pakistan Bureau of Statistics (PBS) Weekly SPI**: `2,880` authentic observations across `17` verified cities and `16` staple commodities (reproducible ingestion scripts; raw third-party downloads are not redistributed in Git).
- **Lahore Retailer Pilot (Avenzo)**: `42` verified observations (`10/10` live URL checks).
- **Synthetic Demo Mode**: Strictly isolated (`0` demo rows in the live database).

See [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) and [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

---

## Local Installation & Running

### Prerequisites
- Python `3.12+`
- Node.js `22+`

### Backend
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python scripts/init_production_db.py
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

### Frontend
```bash
cd frontend
npm ci
VITE_BACKEND_URL=http://127.0.0.1:8001 npm run dev -- --host 127.0.0.1 --port 5173
```

---

## Testing Commands
```bash
# Backend Pytest suite (deterministic / mocked AI)
cd backend && pytest -v

# Backend dependency security audit
cd backend && pip-audit

# Frontend typecheck, lint, production build, and Vitest
cd frontend && npx tsc --noEmit && npm run lint && npm run build && npm test -- --run

# Playwright Chromium E2E & EN+UR accessibility audit
cd frontend && npx playwright test --project=desktop-chromium
```

---

## Docker (Single-Origin Production Container)
```bash
docker build -t rashan360-ai:v0.1.0-buildathon .
docker run -d --name rashan360 \
  -p 8001:8001 \
  -v rashan360_data:/data \
  -e GEMINI_API_KEY="your-key-here" \
  rashan360-ai:v0.1.0-buildathon
```
See [docs/DOCKER_GUIDE.md](docs/DOCKER_GUIDE.md) and [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md).

---

## Security & Privacy Highlights
- `GEMINI_API_KEY` is strictly server-side (`backend/.env` / platform secrets); never exposed in `VITE_*` or frontend bundles.
- HttpOnly session cookies (`Secure` in production), double-submit `X-CSRF-Token`, cross-household `404` isolation.
- All 16 private API prefixes return `Cache-Control: no-store, private` and are enforced `NetworkOnly` in the PWA Service Worker.
- See [SECURITY.md](SECURITY.md) and [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md).

## Known Limitations
- Punjab DOI notified-price automated download feed is currently unavailable (manual verified import retained).
- Live supermarket pilot coverage is limited to Lahore (Avenzo) plus user-entered private Kiryana quotations.
- Handwritten Urdu receipts, manual screen reader testing (NVDA/VoiceOver), and physical mobile PWA installation are not yet verified.
- Adaptive event processing runs via `durable_sqlite_outbox_post_commit` (not a 24/7 background scraper).

## Team & License
- **Team**: *Agents of Change* (Buildathon submission — `v0.1.0-buildathon`).
- **License**: Apache License 2.0 ([LICENSE](LICENSE)) — Copyright 2026 Team *Agents of Change*.
- **Live Demo URL**: *Pending owner approval and public deployment.*
