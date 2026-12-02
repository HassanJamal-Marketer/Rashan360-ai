# Rashan360 AI — Public Demo Start & Stop Guide (Windows PowerShell)

No credentials are stored in these scripts (`GEMINI_API_KEY` is loaded server-side from `backend/.env`). Neither script touches dev servers (`5173`, `8001`) or unrelated processes (`8000`).

## Start Isolated Production Demo + Public Cloudflare Quick Tunnel
```powershell
cd E:\Rashan360
.\scripts\start_buildathon_demo.ps1
```
- Ensures `frontend/dist` and isolated `backend/demo_public.db` exist.
- Starts single-origin FastAPI on `http://127.0.0.1:8080` (`APP_ENV=production`, `SERVE_FRONTEND_DIST=true`, `PUBLIC_BUILDATHON_DEMO=true`, conservative free-tier AI limits `6/min` session, `12/min` IP, `20/min` global, `150/day` global — note: in-memory counters reset on server restart).
- Waits for `/api/v1/health/ready`, launches `cloudflared tunnel --url http://127.0.0.1:8080`, and prints the generated `https://*.trycloudflare.com` URL.

## Stop Public Tunnel & Isolated Demo Server Safely
```powershell
cd E:\Rashan360
.\scripts\stop_buildathon_demo.ps1
```
- Stops ONLY the Cloudflare Quick Tunnel and port `8080` demo server; leaves dev ports `5173`, `8001`, and `8000` running untouched.

## Physical Mobile PWA Testing Checklist (Owner Verification)
- **Android (Chrome)**: Open the public HTTPS URL → tap browser menu → **Install app** / **Add to Home screen** → test standalone launch, EN/UR RTL, synthetic sample workflow, and offline `/prices` reload.
- **iOS (Safari)**: Open the public HTTPS URL → tap **Share** → **Add to Home Screen** → test standalone launch, EN/UR RTL, and offline `/prices` reload.
- **Status**: **`NOT TESTED`** (awaits owner verification on physical Android/iOS devices).
