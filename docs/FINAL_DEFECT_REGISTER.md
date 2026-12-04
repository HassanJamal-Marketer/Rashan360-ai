# Rashan360 AI — Final Defect Register (Phase 14.6)

| ID | Severity | Component | Description | Status |
| :--- | :--- | :--- | :--- | :--- |
| `DEF-001` | **P3 (Low)** | `frontend/src/pages/AssistantPage.tsx` | `+13px` horizontal overflow on `/assistant` at ultra-narrow `320px` width (`0px` at `≥360px` and on all other 7 routes at `320px`). | Open (Documented; non-blocking) |
| `DEF-002` | **P3 (Low)** | `backend/app/main.py` CSP vs `frontend/index.html` | Strict `style-src 'self' 'unsafe-inline'` blocks external `fonts.googleapis.com` stylesheet in browser console; app falls back cleanly to system/local sans & Arabic fonts with zero layout breakage. | Open (Documented; non-blocking) |
| `DEF-003` | **External Block** | Punjab DOI Notified Prices | Automated download feed on `doi.punjab.gov.pk` unavailable; manual verified import retained and honestly disclosed. | Externally Blocked |
| `DEF-004` | **Operational Limit** | Cloudflare Quick Tunnel | Ephemeral `trycloudflare.com` URL changes on restart and requires host laptop awake/online; not permanent hosting. | Documented Limitation |
| `DEF-005` | **Not Tested** | Physical Smartphones | Android Chrome & iOS Safari physical device install and native camera capture await owner device check. | Pending Owner Device Check |

**P0 Critical Defects**: `0`  
**P1 High Defects**: `0`
