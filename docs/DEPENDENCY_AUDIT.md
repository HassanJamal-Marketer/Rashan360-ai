# Rashan360 AI — Dependency Security Audit (Phase 13)

**Date**: 2026-12-01  

## 1. Python Backend (`backend/.venv`)
- **Integrity Check (`pip check`)**: Exit code `0` — `No broken requirements found.`
- **Key Pinned / Installed Versions**:
  - `fastapi==0.165.0`
  - `pydantic==2.14.4`
  - `sqlalchemy` (2.x) + `alembic`
  - `google-adk==2.15.1`
  - `google-genai==2.34.0`
  - `rapidfuzz`
  - `pytest`
- **Action**: Keep `google-adk` and `google-genai` version-pinned before production builds to avoid breaking schema/SDK changes.

## 2. Frontend (`frontend/package.json`)
- **Production Dependencies (`npm audit --omit=dev`)**: **`found 0 vulnerabilities`**.
- **Full Dev + Prod Audit (`npm audit --json`)**: Captured in local scratch (`scratch/npm_audit.json`). Dev-only tooling advisories (build/test runners) do not ship in `frontend/dist/`.
- **Build & Type Hygiene**:
  - `npx tsc --noEmit`: 0 errors
  - `npm run lint` (ESLint): 0 errors, 0 warnings
  - `npm run build` (Vite + Workbox PWA): 0 errors, 0 warnings
