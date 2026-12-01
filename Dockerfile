# Rashan360 AI — Multi-Stage Production Dockerfile
# Single-origin deployment: compiled React PWA served by FastAPI (1 worker for SQLite safety)

# --- Stage 1: Frontend dependencies ---
FROM node:22-alpine AS frontend-deps
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

# --- Stage 2: Frontend production build ---
FROM frontend-deps AS frontend-build
COPY frontend/ ./
ENV VITE_BACKEND_URL=""
RUN npm run build

# --- Stage 3: Python production dependencies ---
FROM python:3.12-slim AS backend-deps
WORKDIR /app/backend
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# --- Stage 4: Minimal non-root production runtime ---
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    APP_ENV=production \
    PORT=8001 \
    DATABASE_URL=sqlite:////data/rashan360.db \
    SERVE_FRONTEND_DIST=true \
    FRONTEND_DIST_DIR=/app/frontend/dist \
    TRUST_PROXY_HEADERS=true \
    HSTS_ENABLED=true

WORKDIR /app/backend

# Create non-root user and writable persistent /data directory
RUN groupadd --system rashan360 \
    && useradd --system --gid rashan360 --create-home rashan360 \
    && mkdir -p /data /app/frontend/dist \
    && chown -R rashan360:rashan360 /data /app

COPY --from=backend-deps /opt/venv /opt/venv
COPY --chown=rashan360:rashan360 backend/app ./app
COPY --chown=rashan360:rashan360 backend/migrations ./migrations
COPY --chown=rashan360:rashan360 backend/scripts ./scripts
COPY --chown=rashan360:rashan360 backend/alembic.ini ./alembic.ini
COPY --from=frontend-build --chown=rashan360:rashan360 /app/frontend/dist /app/frontend/dist

USER rashan360

VOLUME ["/data"]
EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; port=os.environ.get('PORT','8001'); urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/health/live', timeout=3)"

# Idempotent DB migration + catalog seed, then single-worker Uvicorn for SQLite safety
CMD ["sh", "-c", "python scripts/init_production_db.py && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8001} --workers 1"]
