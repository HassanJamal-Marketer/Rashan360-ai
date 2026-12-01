# Agent Session Management, Confirmation Policy, Execution Trace & Security (`Phase 9`)

## Session Separation (`assistant_conversations`)
- Separates: (1) HTTP-only `rashan360_session` household cookie, (2) `assistant_conversations.id`, and (3) internal `adk_session_id` (NEVER exposed to clients).
- Cross-household access to conversations, messages, tool events, or pending actions returns `HTTP 404`.
- Conversation history passed on fresh in-memory ADK session creation is bounded to the last 4 messages (max 400 chars each).
- `DELETE /api/v1/assistant/conversations/{id}` cascades deletion of all messages, tool events, and pending actions.

## Server-Controlled Human Confirmation (`confirmation_service.py`)
- Pending actions (`APPROVE_SHOPPING_PLAN`, `RECORD_RECEIPT_PURCHASE`, `RECORD_BUDGET_ADJUSTMENT`) are bound to `household_id`, `conversation_id`, `canonical_payload_json`, `household_state_hash`, `single_use_token`, and `expires_at` (`15 min`).
- Execution uses a serialized lock + atomic conditional `UPDATE ... WHERE status='pending'` (`rowcount == 1`).
- Replay, expiry, stale `household_state_hash`, modified canonical payload, and concurrent duplicate clicks all return `HTTP 409 Conflict`.

## Real Tool Execution Trace (`assistant_tool_events`)
- Every tool call executed inside `ToolExecutionContext.execute_tracked()` persists genuine `tool_name`, `execution_id`, `started_at`, `completed_at`, `duration_ms`, `status`, `safe_summary`, and `source_references`.
- Never fabricates steps and never exposes hidden chain-of-thought, raw prompts, or credentials.
