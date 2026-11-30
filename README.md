# Rashan360 AI

**Every Rupee Matters. Every Household Counts.**

Rashan360 AI is a mobile-first, responsive Progressive Web App and adaptive household grocery affordability & consumer protection agent built for Pakistani households by **Team Agents of Change** for the Google DevFest Buildathon.

## Core Modules
1. **Rashan Rescue** (`/rescue`) — Salary-cycle grocery budgeting and whole-package basket planning.
2. **HaqCheck 2.0** (`/haqcheck`) — Three-layer evidence-backed receipt auditing (billing math, shelf vs. checkout, official notified prices).
3. **Kiryana Connect** (`/kiryana`) — Digitize handwritten local shop quotations, WhatsApp price lists, and bills.
4. **MartCompare** (`/compare`) — City-specific complete basket comparison across supermarkets and local shops (Lahore pilot).
5. **PricePulse** (`/prices`) — Official PBS & district notified commodity prices plus personal household inflation tracking.
6. **Adaptive Agent** (`/assistant`) — Gemini + Google ADK agentic workflow for budget optimization and replanning with explicit user approval.

## Repository Structure
- `frontend/` — React + TypeScript + Vite + Tailwind CSS v4
- `backend/` — Python + FastAPI + Pydantic + SQLAlchemy + SQLite + Alembic
- `data/` — Local raw, processed, and demo data boundaries
- `docs/` — Architecture, specifications, security/agent policies, decisions, and progress logs
- `scripts/` — Helper automation scripts

## Prerequisites (Windows)
- Git 2.40+
- Node.js 20+ and npm 10+
- Python 3.12+ (with `venv`)

## Local Setup & Startup (Windows PowerShell)

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
alembic upgrade head
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
```

### 3. Run Backend (Terminal 1)
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- Health check: `http://127.0.0.1:8000/api/v1/health`
- Version info: `http://127.0.0.1:8000/api/v1/version`

### 4. Run Frontend (Terminal 2)
```powershell
cd frontend
npm run dev
```
- Web app: `http://127.0.0.1:5173` (proxies `/api` requests to `http://127.0.0.1:8000`)

### 5. Run Tests & Production Build
```powershell
# Backend tests
cd backend
.\.venv\Scripts\Activate.ps1
pytest

# Frontend typecheck, tests, and production build
cd frontend
npm run typecheck
npm test
npm run build
```

## Documentation
See [`docs/PROJECT_SPEC.md`](docs/PROJECT_SPEC.md), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/BUILD_PROGRESS.md`](docs/BUILD_PROGRESS.md), and [`AGENTS.md`](AGENTS.md).
