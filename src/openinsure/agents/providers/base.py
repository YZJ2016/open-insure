"""Abstract LLM Provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class LLMToolCall:
    """Represents a single tool/function call emitted by an LLM."""

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMResponse:
    """Normalized response returned by any LLMProvider."""

    content: str
    model: str
    provider: str
    tool_calls: list[LLMToolCall] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    execution_time_ms: int = 0
    finish_reason: str = "stop"
    raw: dict[str, Any] = field(default_factory=dict)


class LLMProvider(ABC):
    """Abstract interface for calling a chat/completion model."""

    @property
    @abstractmethod
    def is_available(self) -> bool:
        """Whether this provider is configured and ready to serve requests."""
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured model identifier."""
        ...

    @abstractmethod
    async def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        json_mode: bool = False,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        timeout: float | None = None,
    ) -> LLMResponse:
        """Execute a chat completion request."""
        ...
