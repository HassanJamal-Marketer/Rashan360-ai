# Security Policy — Rashan360 AI

## Supported Version
| Version | Status |
| :--- | :--- |
| `v0.1.0-buildathon` | Active Buildathon / Pilot MVP |

## Security Architecture Summary
- **API Keys**: `GEMINI_API_KEY` is stored strictly server-side (`backend/.env` or hosting secret manager) and never exposed in client bundles or `VITE_*` variables.
- **Sessions & CSRF**: Anonymous household sessions use `HttpOnly`, `SameSite=Lax` cookies (`Secure` enforced in production) paired with double-submit `X-CSRF-Token` headers.
- **Private Cache Exclusion**: All 16 private household/financial API prefixes return `Cache-Control: no-store, private` and are excluded (`NetworkOnly`) from PWA Service Worker caching.
- **AI Safeguards**: 35 typed ADK tools with zero shell/filesystem/raw-SQL/auto-approve capabilities; per-session & per-IP rate limiting (`HTTP 429`); deterministic fallback when AI is unavailable.

## Reporting a Vulnerability
Please **do not** open a public GitHub issue for security vulnerabilities. Report privately to the project maintainers (*Team Agents of Change*) with reproduction steps and impact details so we can remediate before public disclosure.
