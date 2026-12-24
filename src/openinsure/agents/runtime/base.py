"""Unified AgentRuntime contract and explicit execution status semantics."""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class AgentExecutionStatus(StrEnum):
    """Explicit outcome state for every agent invocation."""

    COMPLETED = "completed"
    FALLBACK_RULE = "fallback_rule"
    MODEL_UNAVAILABLE = "model_unavailable"
    TOOL_FAILED = "tool_failed"
    VALIDATION_FAILED = "validation_failed"
    ESCALATED = "escalated"


class AgentInvocationResult(BaseModel):
    """Normalized, auditable result envelope from any AgentRuntime."""

    status: AgentExecutionStatus
    source: str  # "local_runtime" | "foundry" | "fallback"
    response: dict[str, Any] = Field(default_factory=dict)
    raw: str = ""
    model: str = ""
    provider: str = ""
    prompt_version: str = "1.0.0"
    confidence: float | None = None
    execution_time_ms: int = 0
    tool_calls_executed: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None

    def to_legacy_dict(self) -> dict[str, Any]:
        """Convert to the dict contract expected by existing services and workflow_engine."""
        out: dict[str, Any] = {
            "status": self.status.value,
            "source": self.source,
            "response": self.response,
            "raw": self.raw,
            "model": self.model,
            "provider": self.provider,
            "prompt_version": self.prompt_version,
            "execution_time_ms": self.execution_time_ms,
            "tool_calls_executed": self.tool_calls_executed,
        }
        if self.confidence is not None:
            out["confidence"] = self.confidence
        if self.error:
            out["error"] = self.error
        return out


class AgentRuntime(ABC):
    """Abstract runtime interface implemented by LocalAgentRuntime and FoundryRuntimeProvider."""

    @property
    @abstractmethod
    def is_available(self) -> bool:
        """Whether this runtime can execute agent invocations."""
        ...

    @abstractmethod
    async def invoke(
        self,
        agent_name: str,
        message: str,
        *,
        conversation_id: str | None = None,
        timeout: float | None = None,
        user_roles: list[str] | None = None,
    ) -> dict[str, Any]:
        """Invoke a named insurance agent and return a normalized result dict."""
        ...
