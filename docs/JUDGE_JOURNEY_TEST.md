# Rashan360 AI — Fresh GDG Judge Journey Report (Phase 14.6)

**Test Context**: Brand-new Chromium browser context (zero cookies, zero `localStorage`) against `https://cute-face-sealed-ended.trycloudflare.com`.

1. **First Load → Usable Sample Household**: **`8,051 ms` (~8.1 seconds)** — zero developer setup, zero API key entry, zero PII requested (no CNIC, phone, address, or registration).
2. **Public Demo Notice & One-Click Sample**: Bilingual notice visible immediately; clicking **"Try Sample Household"** activates isolated sample household view; clicking **"Turn off Demo Mode"** switches cleanly back to live `2,880` PBS + `42` Avenzo prices.
3. **Navigation, Back/Forward & Refresh**: All 8 routes (`/`, `/rescue`, `/haqcheck`, `/kiryana`, `/compare`, `/prices`, `/assistant`, `/settings`) loaded `HTTP 200` with `0` uncaught page errors and `0` unexpected 4xx/5xx responses.
4. **Source Transparency**: `/prices` rendered **`4` clickable official `pbs.gov.pk` links** + `getavenzo.com` link.
5. **Urdu RTL Persistence**: Switching to Urdu applied `dir="rtl"` and `lang="ur"` and persisted cleanly across full browser reload.
6. **Offline PWA Recovery**: Loading `/prices`, going offline (`setOffline(true)`), and reloading rendered the app shell cleanly (`offline_shell_loaded: true`) with **`0` private API endpoints cached** (`privCount: 0`), then recovered smoothly on reconnection (`reconnected_loaded: true`).
7. **Screenshots Captured**: `scratch/final_uat/screenshots/uat_01_fresh_home.png` through `uat_05_offline_prices.png`.
