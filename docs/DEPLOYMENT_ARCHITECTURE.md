# Rashan360 AI — Deployment Architecture & Public Repo Checklist (Phase 13)

**Date**: 2026-12-01  
**Note**: Per project rules, no public deployment or `git push` is performed in Phase 13. This document defines the verified target deployment architecture for Phase 14.

---

## 1. Recommended Production Architecture (SQLite-Safe Single-Instance)
- **Topology**:
  - **Frontend**: Static PWA assets (`frontend/dist/`) served behind HTTPS CDN / reverse proxy (e.g., Cloudflare Pages / Nginx / Fly.io static mount).
  - **Backend**: Single-worker Uvicorn container (`uvicorn app.main:app --workers 1`) attached to a **persistent disk volume** holding `rashan360.db`.
- **Why Single-Worker + Persistent Volume?**
  - SQLite with WAL mode and process-local write serialization (`_CONFIRM_LOCK`, `_CLAIM_LOCK`) + `UNIQUE(household_id, idempotency_key)` passed 100% of load tests (up to 20 concurrent read clients) and 4-thread simultaneous purchase write tests.
  - **Do NOT deploy SQLite onto stateless multi-replica serverless containers or ephemeral filesystems** — doing so risks split-brain writes or data loss on container recycle.
  - For future multi-replica horizontal scaling beyond MVP/pilot, migrate SQLAlchemy/Alembic cleanly to managed PostgreSQL.

## 2. Production Security Requirements
- Serve strictly over **HTTPS** and enable `Secure` cookie flag on session cookies.
- Inject `GEMINI_API_KEY` via platform secrets (never baked into container image or `frontend/dist/`).
- Set explicit production `CORS_ORIGINS` (never `*` with credentials).
- Preserve all HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`) and `Cache-Control: no-store, private` on all 16 private API prefixes.
- Add edge rate limiting on `/api/v1/assistant/*` and `/api/v1/receipts/*` to protect Gemini API quota.

## 3. Public Repository Publication Checklist
- [x] `327` tracked files scanned — zero `.env`, `.db`, `.sqlite`, or `backups/` files tracked.
- [x] Full `git log --all -p` commit history scanned — zero API keys or secret tokens found.
- [x] `frontend/dist/` bundle & Service Worker scanned — zero secret references.
- [x] Authentic PBS (`2,880` rows) and Avenzo (`42` rows) provenance documented honestly; demo fixtures strictly isolated (`0` demo rows in DB).
- [ ] Phase 14: Confirm license, README screenshots, and clean `git push` when explicitly requested by user.
