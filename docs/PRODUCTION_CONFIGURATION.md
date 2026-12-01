# Rashan360 AI — Production Configuration Guide

All settings are typed and validated at startup in [backend/app/config.py](../backend/app/config.py) and templated in [backend/.env.example](../backend/.env.example).

| Variable | Local Dev Default | Production Value | Purpose |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | `development` | `production` | Enables `Secure` cookies, HSTS, and disables `/api/docs` & `/api/redoc` |
| `APP_VERSION` | `0.1.0` | `0.1.0-buildathon` | Exposed safely via `/api/v1/version` |
| `DATABASE_URL` | `sqlite:///./rashan360.db` | `sqlite:////data/rashan360.db` | Persistent SQLite volume path (`PRAGMA foreign_keys=ON`, `busy_timeout=5000`) |
| `SERVE_FRONTEND_DIST` | `false` | `true` | Serves compiled React PWA from FastAPI on same origin |
| `FRONTEND_DIST_DIR` | `../frontend/dist` | `/app/frontend/dist` | Path to Vite production build |
| `TRUST_PROXY_HEADERS` | `false` | `true` (behind Caddy/Nginx/Render only) | Controls whether `X-Forwarded-For` is trusted for IP rate limits |
| `HSTS_ENABLED` | `false` | `true` | Emits `Strict-Transport-Security: max-age=31536000; includeSubDomains` |
| `CORS_ORIGINS` | `http://127.0.0.1:5173,http://localhost:5173` | `https://your-domain.example` | Explicit origin allowlist (never `*` with credentials) |
| `GEMINI_ENABLED` / `ADK_ENABLED` | `true` | `true` (set `false` as emergency AI kill switch) | Cleanly disables live AI while preserving all deterministic features |
| `GEMINI_API_KEY` | *(secret in `backend/.env`)* | Platform secret manager | Never baked into Docker image, Git, or `VITE_*` |
| `GEMINI_MODEL` / `ADK_MODEL` | `gemini-3.5-flash-lite` | `gemini-3.5-flash-lite` | Verified active model (`google-adk==2.15.1`, `google-genai==2.34.0`) |
| `AI_RATE_LIMIT_PER_MINUTE` | `15` | `15` | Per-session sliding-window AI limit (`HTTP 429`) |
| `AI_IP_RATE_LIMIT_PER_MINUTE` | `30` | `30` | Per-IP sliding-window AI limit (`HTTP 429`) |
| `DEMO_MODE` | `false` | `false` | Keeps synthetic demo fixtures strictly isolated |
