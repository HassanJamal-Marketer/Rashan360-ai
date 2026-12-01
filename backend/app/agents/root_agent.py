"""Genuine Google ADK root agent builder (`rashan360_agent`).

Architecture decision:
- Single root `google.adk.agents.LlmAgent` with 6 logically grouped, server-authorized
  deterministic tool suites (22 tools total).
- Avoids unnecessary multi-agent hop latency and quota multiplication while keeping
  every financial calculation strictly deterministic in backend Python services.
"""

from __future__ import annotations

from google.adk.agents import LlmAgent

from app.agents.agent_instruction import ROOT_AGENT_INSTRUCTION
from app.agents.tool_registry import build_all_agent_tools
from app.tools.context import ToolExecutionContext


def create_rashan360_root_agent(
    ctx: ToolExecutionContext,
    *,
    model: str,
) -> LlmAgent:
    """Instantiate the genuine Google ADK LlmAgent bound to trusted server-side tools."""
    tools = build_all_agent_tools(ctx)
    return LlmAgent(
        name="rashan360_agent",
        model=model,
        description=(
            "Rashan360 AI household grocery affordability, basket optimization, price intelligence, "
            "and HaqCheck 2.0 consumer protection assistant for Pakistani households."
        ),
        instruction=ROOT_AGENT_INSTRUCTION,
        tools=tools,
    )
