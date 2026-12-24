"""ToolRegistry — RBAC-guarded, idempotent function-calling tool registry for LocalAgentRuntime."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import structlog

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

logger = structlog.get_logger()


@dataclass(frozen=True)
class ToolDefinition:
    """Declarative tool registered for local agent function-calling."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Awaitable[Any] | Any]
    required_roles: tuple[str, ...] = ()
    mutating: bool = False
    metadata: dict[str, str] = field(default_factory=dict)

    def to_openai_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    """Registers and executes tools safely during a local agent tool loop."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self._idempotency_cache: dict[str, dict[str, Any]] = {}

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def to_openai_tools(self, allowed_names: tuple[str, ...] | list[str]) -> list[dict[str, Any]]:
        schemas: list[dict[str, Any]] = []
        for name in allowed_names:
            tool = self._tools.get(name)
            if tool is not None:
                schemas.append(tool.to_openai_schema())
        return schemas

    async def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        user_roles: list[str] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Execute a registered tool with RBAC authorization and idempotency protection."""
        tool = self._tools.get(tool_name)
        if tool is None:
            return {"ok": False, "error": f"Unknown tool: '{tool_name}'"}

        if tool.required_roles:
            roles_set = set(user_roles or [])
            if not roles_set.intersection(tool.required_roles):
                logger.warning(
                    "tool_registry.unauthorized",
                    tool=tool_name,
                    required_roles=tool.required_roles,
                    user_roles=user_roles,
                )
                return {
                    "ok": False,
                    "error": f"Permission denied for tool '{tool_name}' (requires one of {list(tool.required_roles)})",
                }

        if tool.mutating and idempotency_key:
            cache_key = f"{tool_name}:{idempotency_key}"
            if cache_key in self._idempotency_cache:
                return self._idempotency_cache[cache_key]

        try:
            result = tool.handler(**arguments)
            if asyncio.iscoroutine(result):
                result = await result
            envelope = {"ok": True, "result": result}
            if tool.mutating and idempotency_key:
                self._idempotency_cache[f"{tool_name}:{idempotency_key}"] = envelope
            return envelope
        except Exception as exc:
            logger.warning("tool_registry.execution_failed", tool=tool_name, error=str(exc))
            return {"ok": False, "error": str(exc)[:300]}
