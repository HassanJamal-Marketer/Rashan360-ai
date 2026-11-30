# Rashan360 AI — Architectural & Engineering Decisions

## ADR-001: Repository Root Placed Directly in `E:\Rashan360`
- **Date**: 2026-11-30
- **Context**: The prompt suggested a top-level folder `rashan360-ai/`, while the active workspace is already `E:\Rashan360` (empty).
- **Decision**: Place the repository root (`frontend/`, `backend/`, `docs/`, `AGENTS.md`, `.git/`) directly in `E:\Rashan360`.
- **Rationale**: Prevents redundant double nesting (`E:\Rashan360\rashan360-ai\`), ensures Antigravity automatically discovers `AGENTS.md` from the workspace root, and simplifies terminal commands.

## ADR-002: Antigravity Persistent Workspace Rule Format
- **Date**: 2026-11-30
- **Context**: Needed a verified, supported Antigravity rule format without inventing unsupported config files.
- **Decision**: Use root `AGENTS.md` (plain Markdown, no frontmatter, <24 KB) per official Antigravity customization documentation (`agy-customizations/docs/rules.md`).
- **Rationale**: Natively discovered and loaded in every future session in this workspace and all subdirectories.

## ADR-003: Minimal Phase 1 Dependency Footprint
- **Date**: 2026-11-30
- **Context**: Later phases require Google ADK, OR-Tools, Pandas, RapidFuzz, Recharts, i18next, and Vite PWA.
- **Decision**: Install only Phase 1 core dependencies now (FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy, Alembic, Pytest, HTTPX on backend; React, React Router, Vite, Tailwind CSS v4, Lucide React, Vitest, Testing Library on frontend).
- **Rationale**: Keeps Phase 1 fast, clean, deterministic, and avoids unused heavy packages before their respective phases.

## ADR-004: Frontend-to-Backend Communication via Vite Proxy + Explicit CORS
- **Date**: 2026-11-30
- **Context**: Frontend dev server runs on `127.0.0.1:5173`, backend runs on `127.0.0.1:8000`.
- **Decision**: Configure Vite dev proxy for `/api` → `http://127.0.0.1:8000` and also configure restricted CORS origins (`http://127.0.0.1:5173`, `http://localhost:5173`) in FastAPI.
- **Rationale**: Same-origin `/api/v1/*` requests work seamlessly in both local dev and future single-origin production deployment, while restricted CORS supports direct API testing without using unsafe wildcards.

## ADR-005: Pytest `pythonpath` in `backend/pyproject.toml`
- **Date**: 2026-11-30
- **Context**: Invoking `pytest` directly on Windows did not include `backend/` on `sys.path`, causing `ModuleNotFoundError: No module named 'app'`.
- **Decision**: Add `backend/pyproject.toml` with `[tool.pytest.ini_options] pythonpath = ["."]` and `testpaths = ["tests"]`.
- **Rationale**: Ensures `pytest` runs reliably from `backend/` without requiring manual `PYTHONPATH` environment exports.

## ADR-006: Typed Zero-Bloat i18n Context & React Context State for Phase 2
- **Date**: 2026-11-30
- **Context**: Phase 2 requires English + Urdu UI with RTL support, versioned `localStorage` persistence, corruption recovery, and strict Demo Mode isolation without adding unnecessary heavy state libraries.
- **Decision**: Implement `AppStateContext` with versioned `rashan360.v1.*` keys and typed English/Urdu translation dictionaries (`src/i18n/translations.ts`), syncing `html[lang]` and `html[dir]`. Full `i18next` migration/review remains available for Phase 12 if needed.
- **Rationale**: Zero extra runtime bundle overhead, strict TypeScript checking on every translation key, and deterministic testability.

## ADR-007: Phase 2 Package Additions (`recharts` + ESLint 9)
- **Date**: 2026-11-30
- **Context**: PricePulse requires responsive Recharts trend visualization, and Phase 2 acceptance criteria require `npm run lint` to pass.
- **Decision**: Install `recharts` (runtime) and ESLint 9 flat config (`eslint`, `@eslint/js`, `typescript-eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-react-refresh`, `globals`) as dev dependencies.
- **Rationale**: Directly fulfills Phase 2 charting and linting requirements with no extraneous UI libraries.

## ADR-008: Phase 3 Backend Dependencies (`rapidfuzz` + `tzdata`) & Double-Submit CSRF
- **Date**: 2026-11-30
- **Context**: Phase 3 requires multilingual fuzzy candidate retrieval (`RapidFuzz`), `Asia/Karachi` calendar date calculations on Windows (`tzdata`), and anonymous session isolation with CSRF defense.
- **Decision**: Pin `rapidfuzz==3.12.2` and `tzdata==2025.1` (with a safe UTC+05:00 fallback in `app/utils/finance.py`), and implement server-issued SHA-256-hashed `HttpOnly` session cookies (`rashan360_session`) paired with double-submit `X-CSRF-Token` validation (`rashan360_csrf`).
- **Rationale**: Keeps infrastructure zero-cost (SQLite + FastAPI, no Redis/Postgres) while enforcing real session isolation and CSRF protection.

## ADR-009: Phase 4 PBS Excel Ingestion (`openpyxl`) & Honest Notified-Price Block
- **Date**: 2026-11-30
- **Context**: Authentic PBS Weekly SPI Annexures are published openly in `.xlsx` format (`Appendix-A` with city-level MIN/AVG/MAX across 17 cities), whereas `doi.punjab.gov.pk/prices` provides no downloadable notified rate lists and returns `403` on `robots.txt`.
- **Decision**: Install only `openpyxl==3.1.5` (no unnecessary PDF/HTML scraper bloat), build deterministic `pbs_spi_xlsx_v1` parser + `pbs_spi_map_v1` mapper, and honestly classify Notified-Price integration as `BLOCKED` while providing the deterministic `NotifiedPriceApplicabilityService` and verified manual CSV importer.
- **Rationale**: Maximizes data fidelity (12/12 exact cell matches across 2,880 observations) while strictly honoring anti-fabrication and website access policies.
