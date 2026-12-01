# Google ADK Integration (`Phase 9`)

## Verified Pinned Dependencies (`backend/requirements.txt`)
- `google-adk==2.15.1`
- `google-genai==2.34.0` (verified compatible with Phase 8 `client.interactions.create()` + `gemini-3.5-flash-lite`)
- `fastapi==0.165.0`
- `pydantic==2.14.4`

## Configuration (`backend/.env` / `backend/app/config.py`)
- `ADK_ENABLED=true`
- `ADK_MODEL=gemini-3.5-flash-lite`
- `ADK_MAX_TOOL_CALLS=10`
- `ADK_MAX_TURNS=5`
- `ADK_REQUEST_TIMEOUT_SECONDS=60`
- `ADK_MAX_INPUT_CHARS=2000`
- `GEMINI_API_KEY` remains strictly backend-only (never in `VITE_*`, frontend code, API responses, or Git).
- Non-sensitive status endpoint: `GET /api/v1/assistant/status`.
