# Rashan360 AI — Phase 12 PWA Architecture, Offline Cache Policy & Accessibility Guide

## 1. Progressive Web App (PWA) Configuration
- **Integration**: `vite-plugin-pwa` v2.0.0 (`generateSW`, `registerType: 'prompt'`) in `frontend/vite.config.ts`.
- **Web App Manifest (`dist/manifest.webmanifest`)**:
  - `name`: `Rashan360 AI` · `short_name`: `Rashan360`
  - `start_url`: `/` · `scope`: `/` · `display`: `standalone`
  - `theme_color`: `#14532D` · `background_color`: `#F8FAFC`
  - Original Rashan360 PNG icons in `frontend/public/icons/`: `icon-192.png`, `icon-512.png`, `icon-maskable-512.png` (`purpose: "maskable"`), `apple-touch-icon.png` (`180x180`).
- **Install Experience**: `OfflineAndPwaBanner.tsx` listens for the real browser `beforeinstallprompt` event (never shows a fake install button) and remembers user dismissal.

## 2. Strict Service Worker Cache & Private Data Protection Policy
- **Application Shell**: Precached (`24` entries, `1,068.71 KiB`) with `cleanupOutdatedCaches: true` and `navigateFallback: '/index.html'` (denylisting `/api/*`).
- **Public Market Cache Allowlist (`rashan360-public-market-v1`)**:
  - Strictly limited to GET requests matching `^/api/v1/(prices/(latest|history|changes|sources)|analytics/market/|catalog/)`.
  - Handler: `NetworkFirst` (`networkTimeoutSeconds: 5`, `maxEntries: 60`, `maxAgeSeconds: 86400`, HTTP `200` only).
- **Private Household APIs (`NetworkOnly` + `Cache-Control: no-store, private, max-age=0`)**:
  - Backend middleware in `backend/app/main.py` sets `Cache-Control: no-store, private, max-age=0` and `Pragma: no-cache` on all private prefixes (`/api/v1/household`, `/planner`, `/haqcheck`, `/quotations`, `/assistant`, `/adaptive`, `/notifications`, `/analytics/baskets`, `/spending`, `/budget`, `/purchasing-power`, `/insights`).
  - Service Worker explicitly routes all private API prefixes to `NetworkOnly`.
  - Verified via Playwright Cache Storage audit: **0 private API URLs cached**.
- **Offline Financial Mutations**: Blocked (`NetworkOnly`), never queued in background sync, never falsely reported as succeeded.

## 3. Urdu Localization, RTL & Low-Bandwidth Performance
- **Translation Parity**: 100% EN/UR key parity verified in `tests/Localization.test.tsx`; `lang="ur"` and `dir="rtl"` persist across reloads without mutating household state.
- **RTL & Mixed-Direction Content**: `html[dir="rtl"]` sets Arabic/Urdu font stack with `line-height: 1.7`; `.bidi-isolate` isolates PKR amounts/dates/units; `.skip-link` provides keyboard skip-to-content navigation.
- **Route-Based Code Splitting (`App.tsx`)**:
  - Initial main bundle (`dist/assets/index-*.js`): **495.34 kB → 283.00 kB** (`-42.9%` raw; **130.99 kB → 86.43 kB** gzip).
  - `vendor-charts` (`473.97 kB`) deferred until `/prices` is visited.
