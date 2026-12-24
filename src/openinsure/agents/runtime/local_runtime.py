"""LocalAgentRuntime — provider-agnostic local multi-turn agent executor with tool loop and strict validation."""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING, Any

import structlog

from openinsure.agents.runtime.base import (
    AgentExecutionStatus,
    AgentInvocationResult,
    AgentRuntime,
)
from openinsure.agents.runtime.registry import AgentRegistry
from openinsure.agents.runtime.tool_registry import ToolRegistry
from openinsure.agents.runtime.validator import validate_agent_output

if TYPE_CHECKING:
    from openinsure.agents.providers.base import LLMProvider

logger = structlog.get_logger()


class LocalAgentRuntime(AgentRuntime):
    """Executes OpenInsure agents locally against any OpenAI-compatible LLM provider."""

    def __init__(
        self,
        provider: LLMProvider,
        *,
        registry: AgentRegistry | None = None,
        tool_registry: ToolRegistry | None = None,
        max_tool_rounds: int = 5,
    ) -> None:
        self._provider = provider
        self._registry = registry or AgentRegistry()
        self._tool_registry = tool_registry or ToolRegistry()
        self._max_tool_rounds = max(1, max_tool_rounds)
        self._conversations: dict[str, list[dict[str, Any]]] = {}

    @property
    def is_available(self) -> bool:
        return self._provider.is_available

    @property
    def registry(self) -> AgentRegistry:
        return self._registry

    @property
    def tool_registry(self) -> ToolRegistry:
        return self._tool_registry

    async def invoke(
        self,
        agent_name: str,
        message: str,
        *,
        conversation_id: str | None = None,
        timeout: float | None = None,
        user_roles: list[str] | None = None,
    ) -> dict[str, Any]:
        agent_def = self._registry.get(agent_name)
        start = time.monotonic()

        if not self._provider.is_available:
            return AgentInvocationResult(
                status=AgentExecutionStatus.MODEL_UNAVAILABLE,
                source="fallback",
                model=self._provider.model_name,
                provider="openai_compatible",
                prompt_version=agent_def.prompt_version,
                error="Local LLM provider is not configured (set OPENINSURE_LLM_BASE_URL and OPENINSURE_LLM_MODEL)",
            ).to_legacy_dict()

        messages: list[dict[str, Any]] = [{"role": "system", "content": agent_def.system_instructions}]
        if conversation_id and conversation_id in self._conversations:
            messages.extend(self._conversations[conversation_id])
        messages.append({"role": "user", "content": message})

        tool_schemas = self._tool_registry.to_openai_tools(agent_def.allowed_tools)
        executed_tools: list[dict[str, Any]] = []
        last_model = self._provider.model_name
        last_raw = ""

        try:
            for _round in range(self._max_tool_rounds):
                llm_resp = await self._provider.complete(
                    messages,
                    tools=tool_schemas or None,
                    json_mode=agent_def.json_mode and not tool_schemas,
                    temperature=agent_def.temperature,
                    max_tokens=agent_def.max_tokens,
                    timeout=timeout,
                )
                last_model = llm_resp.model or last_model
                last_raw = llm_resp.content

                if not llm_resp.tool_calls:
                    break

                # Append assistant tool-call turn
                messages.append(
                    {
                        "role": "assistant",
                        "content": llm_resp.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                            }
                            for tc in llm_resp.tool_calls
                        ],
                    }
                )
                for tc in llm_resp.tool_calls:
                    tool_result = await self._tool_registry.execute(
                        tc.name,
                        tc.arguments,
                        user_roles=user_roles,
                        idempotency_key=tc.id,
                    )
                    executed_tools.append(
                        {"id": tc.id, "name": tc.name, "arguments": tc.arguments, "ok": tool_result.get("ok", False)}
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(tool_result, default=str),
                        }
                    )
            else:
                elapsed_ms = int((time.monotonic() - start) * 1000)
                return AgentInvocationResult(
                    status=AgentExecutionStatus.TOOL_FAILED,
                    source="local_runtime",
                    raw=last_raw,
                    model=last_model,
                    provider="openai_compatible",
                    prompt_version=agent_def.prompt_version,
                    execution_time_ms=elapsed_ms,
                    tool_calls_executed=executed_tools,
                    error=f"Exceeded max tool-calling rounds ({self._max_tool_rounds})",
                ).to_legacy_dict()

        except Exception as exc:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            logger.warning("local_runtime.invocation_failed", agent=agent_name, error=str(exc))
            return AgentInvocationResult(
                status=AgentExecutionStatus.MODEL_UNAVAILABLE,
                source="fallback",
                model=last_model,
                provider="openai_compatible",
                prompt_version=agent_def.prompt_version,
                execution_time_ms=elapsed_ms,
                tool_calls_executed=executed_tools,
                error=str(exc)[:300],
            ).to_legacy_dict()

        elapsed_ms = int((time.monotonic() - start) * 1000)
        parsed, err = validate_agent_output(
            last_raw,
            required_fields=agent_def.required_output_fields,
        )
        if err is not None or parsed is None:
            return AgentInvocationResult(
                status=AgentExecutionStatus.VALIDATION_FAILED,
                source="local_runtime",
                response={"parse_error": True},
                raw=last_raw,
                model=last_model,
                provider="openai_compatible",
                prompt_version=agent_def.prompt_version,
                execution_time_ms=elapsed_ms,
                tool_calls_executed=executed_tools,
                error=err or "Response validation failed",
            ).to_legacy_dict()

        if conversation_id:
            history = self._conversations.setdefault(conversation_id, [])
            history.append({"role": "user", "content": message})
            history.append({"role": "assistant", "content": last_raw})
            if len(history) > 20:
                self._conversations[conversation_id] = history[-20:]

        raw_conf = parsed.get("confidence")
        confidence: float | None = None
        if raw_conf is not None:
            try:
                confidence = max(0.0, min(1.0, float(raw_conf)))
            except (TypeError, ValueError):
                confidence = None

        return AgentInvocationResult(
            status=AgentExecutionStatus.COMPLETED,
            source="local_runtime",
            response=parsed,
            raw=last_raw,
            model=last_model,
            provider="openai_compatible",
            prompt_version=agent_def.prompt_version,
            confidence=confidence,
            execution_time_ms=elapsed_ms,
            tool_calls_executed=executed_tools,
        ).to_legacy_dict()
