# Rashan360 AI — Deployment Guide (Phase 14)

**Version**: `v0.1.0-buildathon`  
**Status**: Prepared & locally verified; public cloud deployment awaits explicit owner approval.

---

## 1. Single-Origin Production Architecture
Rashan360 AI builds into a single multi-stage Docker image ([Dockerfile](../Dockerfile)):
- **Compiled React PWA** (`frontend/dist/`) served directly by FastAPI (`SERVE_FRONTEND_DIST=true`).
- **REST & ADK APIs** under `/api/v1/*` with strict JSON `404` responses for unknown `/api/*` paths (never falls back to `index.html`).
- **SQLite Database** at `/data/rashan360.db` (`DATABASE_URL=sqlite:////data/rashan360.db`), run with **`--workers 1`** for SQLite write safety.

## 2. Deployment Steps (Persistent VM — OCI Always Free or GCP `e2-micro`)
1. Provision a Linux VM with Docker and attach a local persistent disk mounted at `/var/lib/rashan360/data` (owned by UID/GID of container user or `chmod 775`).
2. Pull or build the image from the approved GitHub repository:
   ```bash
   docker build -t rashan360-ai:v0.1.0-buildathon .
   ```
3. Run the container with server-side secrets (never bake `GEMINI_API_KEY` into the image):
   ```bash
   docker run -d --name rashan360 --restart unless-stopped \
     -p 127.0.0.1:8001:8001 \
     -v /var/lib/rashan360/data:/data \
     -e APP_ENV=production \
     -e DATABASE_URL=sqlite:////data/rashan360.db \
     -e SERVE_FRONTEND_DIST=true \
     -e TRUST_PROXY_HEADERS=true \
     -e HSTS_ENABLED=true \
     -e CORS_ORIGINS=https://your-domain.example \
     -e GEMINI_API_KEY="$GEMINI_API_KEY" \
     rashan360-ai:v0.1.0-buildathon
   ```
4. Place Caddy or Nginx with Let's Encrypt TLS in front of `127.0.0.1:8001` so HTTPS, `Secure` session cookies, and PWA Service Worker registration work cleanly.
5. Verify health probes:
   - `GET https://your-domain.example/api/v1/health/live` → `200 {"status": "alive", ...}`
   - `GET https://your-domain.example/api/v1/health/ready` → `200 {"status": "ready", ...}`

## 3. Temporary Demo-Only Fallback (Render Free Web Service)
- Connect the approved GitHub repo, select **Docker**, set `APP_ENV=production`, `SERVE_FRONTEND_DIST=true`, `TRUST_PROXY_HEADERS=true`, `DATABASE_URL=sqlite:////tmp/rashan360.db`, and add `GEMINI_API_KEY` in Render's secret environment variables.
- **Important**: Clearly disclose to users that free Render instances have ephemeral storage and reset household records on restart/redeploy.
