# Rashan360 AI — System Architecture

## 1. High-Level Architecture
Rashan360 AI uses a decoupled, single-deployable web architecture:
- **Frontend (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS v4 mobile-first PWA. Communicates with the backend via a typed REST API client (`/api/v1/*`). In development, Vite proxies `/api` to the local FastAPI server (`http://127.0.0.1:8000`).
- **Backend (`backend/`)**: Python + FastAPI + Pydantic v2 + SQLAlchemy 2.x + SQLite + Alembic. Hosts REST API endpoints, deterministic optimization services, data ingestion pipelines, and (in Phase 9+) Gemini + Google ADK agent orchestration with typed tools.
- **Persistence**: SQLite (`backend/rashan360.db`, git-ignored) managed via Alembic migrations. Test suites use isolated temporary/in-memory SQLite databases.

## 2. Directory Structure
Repository root is `E:\Rashan360` directly (flattened from the suggested `rashan360-ai/` wrapper so Git root and Antigravity `AGENTS.md` discovery align with the active workspace; see `docs/DECISIONS.md`).

```text
E:\Rashan360\
├── AGENTS.md                 # Persistent Antigravity workspace rule
├── README.md                 # Setup and development guide
├── .gitignore                # Excludes secrets, venv, node_modules, DBs, receipts
├── .github/workflows/        # CI workflow boundary (Phase 13/14)
├── data/
│   ├── raw/                  # Local raw downloads (git-ignored except .gitkeep)
│   ├── processed/            # Local normalized datasets (git-ignored except .gitkeep)
│   └── demo/                 # Explicitly labeled synthetic demo datasets (later phases)
├── docs/                     # Persistent specifications, policies, reports
├── scripts/                  # Utility & ingestion scripts (later phases)
├── backend/
│   ├── .env.example          # Safe environment configuration template
│   ├── alembic.ini           # Alembic configuration
│   ├── requirements.txt      # Pinned Python dependencies
│   ├── migrations/           # Alembic migration scripts
│   ├── app/
│   │   ├── main.py           # FastAPI app factory, CORS, error handlers
│   │   ├── config.py         # Typed Pydantic Settings
│   │   ├── logging_config.py # Structured safe logging (no raw secrets/receipts)
│   │   ├── db.py             # SQLAlchemy engine, session, connectivity check
│   │   ├── api/v1/           # Versioned API routers (health, version, future modules)
│   │   ├── models/           # SQLAlchemy ORM models (Phase 3+)
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── repositories/     # Data access layer (Phase 3+)
│   │   ├── services/         # Domain business logic (Phase 3+)
│   │   ├── ingestion/        # pbs/, retailers/, kiryana/ pipelines (Phase 4-5)
│   │   ├── optimization/     # Deterministic Python / OR-Tools solvers (Phase 6-7)
│   │   ├── agents/           # Google ADK agents (Phase 9-10)
│   │   ├── tools/            # Typed ADK tool definitions (Phase 9-10)
│   │   ├── security/         # File validation, SSRF allowlists, auth (Phase 5/8/13)
│   │   └── utils/            # Fixed-precision money, unit normalization helpers
│   └── tests/                # Pytest test suite
└── frontend/
    ├── package.json          # Dependencies & scripts
    ├── vite.config.ts        # Vite + Tailwind v4 + /api dev proxy + Vitest config
    ├── tsconfig.json         # Strict TypeScript config
    ├── public/               # Static assets & PWA manifest (Phase 12)
    ├── src/
    │   ├── main.tsx          # Entry point
    │   ├── App.tsx           # Router & ErrorBoundary
    │   ├── index.css         # Tailwind v4 + Rashan360 design tokens
    │   ├── components/
    │   │   ├── ui/           # Reusable UI primitives
    │   │   └── shared/       # ErrorBoundary, Navigation, StatusBadge
    │   ├── layouts/          # AppShell layout (mobile-first)
    │   ├── pages/            # Route pages (8 routes)
    │   ├── features/         # Domain feature modules (rescue, haqcheck, kiryana, compare, pricepulse, agent)
    │   ├── services/         # Typed API client
    │   ├── hooks/            # Custom React hooks
    │   ├── types/            # Shared TypeScript interfaces
    │   ├── utils/            # Formatting & helper utilities
    │   └── i18n/             # English/Urdu localization (Phase 12)
    └── tests/                # Vitest + Testing Library tests
```

## 3. API Surface (Phases 1–3)
- System: `GET /api/v1/health`, `GET /api/v1/version`
- Public catalog & provenance: `GET /api/v1/cities`, `categories`, `products`, `products/{id}`, `data-sources`, `data-status`, `prices`
- Deterministic utilities: `POST /api/v1/products/normalize`, `products/match`, `units/convert`
- Session-scoped household APIs (HttpOnly cookie + `X-CSRF-Token`): `household`, `budget`, `budget/adjustments`, `pantry`, `requirements`, `quotations`, `receipts`, `plans`, `purchases`, `events`, `DELETE /api/v1/household/data`
- See `docs/DATABASE_SCHEMA.md` and `docs/API_REFERENCE.md` for full table ERD and contract details.

## 4. Planned Deployment Architecture (Phase 14)
Single deployable container (FastAPI serving compiled Vite static assets in production, or verified free-tier equivalent) evaluated in Phase 14 before any provisioning.
