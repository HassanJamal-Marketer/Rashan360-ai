# Rashan360 AI — CI/CD Guide

Workflow file: [.github/workflows/ci.yml](../.github/workflows/ci.yml)

## Jobs & Security Policy
- **Minimal Permissions**: `permissions: { contents: read }`.
- **No Live Gemini Keys in Standard CI**: `GEMINI_ENABLED=false` and `ADK_ENABLED=false`; all 72 backend tests and 22 frontend tests run deterministically with isolated temporary SQLite databases (`init_production_db.py`).
- **Four Parallel/Staged Jobs**:
  1. `backend-test-and-audit`: Python 3.12, `pip install`, `init_production_db.py`, `pytest -v`, and `pip-audit`.
  2. `frontend-build-and-test`: Node 22, `npm ci`, `tsc --noEmit`, `eslint`, `npm run build`, `vitest`, and `npm audit --omit=dev`.
  3. `playwright-e2e`: Chromium E2E + 16-scan EN/UR `axe-core` accessibility verification.
  4. `docker-build-validation`: Multi-stage Docker build check (`push: false`).
- **Execution Status**: Workflow file validated locally; GitHub Actions run status is **`NOT TESTED`** until the repository is published to GitHub after owner approval.
