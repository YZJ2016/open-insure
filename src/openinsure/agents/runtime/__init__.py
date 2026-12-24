"""Unified AgentRuntime package and factory."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from openinsure.agents.providers.foundry_provider import FoundryRuntimeProvider
from openinsure.agents.providers.openai_compatible import OpenAICompatibleProvider
from openinsure.agents.runtime.base import AgentExecutionStatus, AgentInvocationResult, AgentRuntime
from openinsure.agents.runtime.local_runtime import LocalAgentRuntime
from openinsure.agents.runtime.registry import AgentDefinition, AgentRegistry
from openinsure.agents.runtime.tool_registry import ToolDefinition, ToolRegistry
from openinsure.agents.runtime.validator import extract_json_object, validate_agent_output
from openinsure.config import get_settings


def _build_default_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()

    async def _search_knowledge(query: str, top: int = 5) -> list[dict[str, Any]]:
        from openinsure.services.knowledge_search import search_knowledge

        return await search_knowledge(query, top=top)

    registry.register(
        ToolDefinition(
            name="search_knowledge",
            description="Search OpenInsure underwriting guidelines, coverages, precedents, and regulatory rules.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Insurance search query"},
                    "top": {"type": "integer", "description": "Max results", "default": 5},
                },
                "required": ["query"],
            },
            handler=_search_knowledge,
            mutating=False,
        )
    )
    return registry


@lru_cache
def get_agent_runtime() -> Any:
    """Return the active AgentRuntime (``LocalAgentRuntime`` or ``FoundryRuntimeProvider``)."""
    settings = get_settings()
    if settings.resolved_agent_runtime == "local":
        provider = OpenAICompatibleProvider(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            api_key=settings.llm_api_key,
            timeout_seconds=settings.llm_timeout_seconds,
        )
        return LocalAgentRuntime(
            provider,
            registry=AgentRegistry(),
            tool_registry=_build_default_tool_registry(),
        )
    return FoundryRuntimeProvider()


def clear_agent_runtime_cache() -> None:
    """Clear the cached AgentRuntime singleton (used in tests and reconfiguration)."""
    get_agent_runtime.cache_clear()


__all__ = [
    "AgentDefinition",
    "AgentExecutionStatus",
    "AgentInvocationResult",
    "AgentRegistry",
    "AgentRuntime",
    "LocalAgentRuntime",
    "ToolDefinition",
    "ToolRegistry",
    "clear_agent_runtime_cache",
    "extract_json_object",
    "get_agent_runtime",
    "validate_agent_output",
]
