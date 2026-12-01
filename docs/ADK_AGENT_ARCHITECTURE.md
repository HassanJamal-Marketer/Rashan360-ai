# Google ADK Agent Architecture (`Phase 9`)

## Design Decision: Single Root Agent (`rashan360_agent`)
- **Framework**: Official `google-adk==2.15.1` (`google.adk.agents.LlmAgent`, `google.adk.runners.Runner`, `google.adk.sessions.InMemorySessionService`).
- **Why Single Root Agent**: Avoids multi-agent handoff latency and free-tier RPM multiplication (`15 RPM` on `gemini-3.5-flash-lite`) while cleanly organizing `22` typed, deterministic backend tools into 6 logical groups.
- **Zero Duplicated Business Logic**: Every tool directly invokes existing Phase 3–8 backend Python services (`RashanRescueService`, `MartCompareService`, `HaqCheck`, `NotifiedPriceApplicabilityService`, `PBSBenchmarkService`) in-process with zero loopback HTTP calls.
- **Strict Read/Write Separation**: Financial mutations (plan approval, purchase recording, budget adjustment) are NEVER executed inside an ADK tool; `prepare_*` tools only create server-controlled `AssistantPendingAction` proposals requiring an explicit UI/API click.
