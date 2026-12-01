# Rashan360 AI — Docker Container Guide

## Multi-Stage Build ([Dockerfile](../Dockerfile))
1. **`frontend-deps`**: `node:22-alpine` + `npm ci` using `frontend/package-lock.json`.
2. **`frontend-build`**: `npm run build` with `VITE_BACKEND_URL=""` (same-origin `/api/v1/*`).
3. **`backend-deps`**: `python:3.12-slim` virtual environment (`/opt/venv`) from `backend/requirements.txt`.
4. **`runtime`**: Minimal `python:3.12-slim`, non-root user `rashan360`, writable persistent `/data` volume, `HEALTHCHECK` on `/api/v1/health/live`, idempotent startup (`python scripts/init_production_db.py`), and single-worker Uvicorn (`--workers 1`) bound to `0.0.0.0:${PORT:-8001}`.

## Commands
```bash
docker build -t rashan360-ai:v0.1.0-buildathon .
docker run -d --name rashan360 \
  -p 8001:8001 \
  -v rashan360_data:/data \
  -e GEMINI_API_KEY="your-key-here" \
  rashan360-ai:v0.1.0-buildathon
```

## Local Verification Status
- **Docker CLI on Developer Workstation**: Not installed (`DOCKER_UNAVAILABLE`), so local `docker build` / `docker run` is reported honestly as **`NOT TESTED`**.
- **CI Validation**: `.github/workflows/ci.yml` includes a dedicated `docker-build-validation` job (`docker/build-push-action@v6`, `push: false`) that validates the `Dockerfile` on Ubuntu runners upon publication.
- **Equivalent Local Single-Origin & Persistence Verification**: Verified in `backend/tests/test_phase14_production.py` (`SERVE_FRONTEND_DIST=true` against `frontend/dist/`, all 8 routes, `/manifest.webmanifest`, `/sw.js`, `/api/*` JSON 404 isolation, and SQLite persistence across full app restarts).
