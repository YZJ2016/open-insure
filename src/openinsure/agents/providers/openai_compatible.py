"""Generic OpenAI-Compatible async LLM provider (vLLM, Ollama, OpenAI, DeepSeek, Qwen, LiteLLM)."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx
import structlog

from openinsure.agents.providers.base import LLMProvider, LLMResponse, LLMToolCall

logger = structlog.get_logger()

_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


class _SimpleCircuitBreaker:
    """Lightweight circuit breaker preventing cascading failures against a down LLM endpoint."""

    def __init__(self, failure_threshold: int = 5, recovery_seconds: float = 30.0) -> None:
        self._threshold = failure_threshold
        self._recovery = recovery_seconds
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def is_open(self) -> bool:
        if self._opened_at is None:
            return False
        if (time.monotonic() - self._opened_at) >= self._recovery:
            self._opened_at = None
            self._failures = 0
            return False
        return True

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._threshold:
            self._opened_at = time.monotonic()


def _parse_tool_arguments(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str) and raw_args.strip():
        try:
            parsed = json.loads(raw_args)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except json.JSONDecodeError:
            return {"_raw": raw_args}
    return {}


class OpenAICompatibleProvider(LLMProvider):
    """Calls any OpenAI-compatible ``/chat/completions`` endpoint asynchronously via ``httpx``."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._external_client = http_client
        self._cb = _SimpleCircuitBreaker()

    @property
    def is_available(self) -> bool:
        return bool(self._base_url and self._model)

    @property
    def model_name(self) -> str:
        return self._model

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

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
        if not self.is_available:
            msg = "OpenAICompatibleProvider requires both base_url and model"
            raise RuntimeError(msg)
        if self._cb.is_open:
            msg = "LLM circuit breaker is open"
            raise RuntimeError(msg)

        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        elif json_mode:
            payload["response_format"] = {"type": "json_object"}

        url = f"{self._base_url}/chat/completions"
        eff_timeout = timeout if timeout is not None else self._timeout
        start = time.monotonic()
        last_exc: Exception | None = None

        for attempt in range(1 + self._max_retries):
            try:
                data = await self._post(url, payload, eff_timeout)
                elapsed_ms = int((time.monotonic() - start) * 1000)
                self._cb.record_success()
                return self._parse_response(data, elapsed_ms)
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                status = exc.response.status_code
                # Some local OpenAI-compatible servers reject response_format=json_object
                if status == 400 and "response_format" in payload:
                    payload.pop("response_format", None)
                    continue
                if status in _RETRYABLE_STATUS and attempt < self._max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                self._cb.record_failure()
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                self._cb.record_failure()
                raise

        self._cb.record_failure()
        raise RuntimeError(f"LLM completion failed: {last_exc}")

    async def _post(self, url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        if self._external_client is not None:
            resp = await self._external_client.post(url, json=payload, headers=self._headers(), timeout=timeout)
            resp.raise_for_status()
            return resp.json()  # type: ignore[no-any-return]
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload, headers=self._headers())
            resp.raise_for_status()
            return resp.json()  # type: ignore[no-any-return]

    def _parse_response(self, data: dict[str, Any], elapsed_ms: int) -> LLMResponse:
        choices = data.get("choices") or []
        if not choices:
            return LLMResponse(
                content="",
                model=str(data.get("model") or self._model),
                provider="openai_compatible",
                execution_time_ms=elapsed_ms,
                raw=data,
            )
        choice = choices[0]
        message = choice.get("message") or {}
        content = str(message.get("content") or "")
        tool_calls: list[LLMToolCall] = []
        for idx, tc in enumerate(message.get("tool_calls") or []):
            fn = tc.get("function") or {}
            tool_calls.append(
                LLMToolCall(
                    id=str(tc.get("id") or f"call_{idx}"),
                    name=str(fn.get("name") or ""),
                    arguments=_parse_tool_arguments(fn.get("arguments")),
                )
            )
        usage_raw = data.get("usage") or {}
        usage = {k: int(v) for k, v in usage_raw.items() if isinstance(v, (int, float))}
        return LLMResponse(
            content=content,
            model=str(data.get("model") or self._model),
            provider="openai_compatible",
            tool_calls=tool_calls,
            usage=usage,
            execution_time_ms=elapsed_ms,
            finish_reason=str(choice.get("finish_reason") or "stop"),
            raw=data,
        )
