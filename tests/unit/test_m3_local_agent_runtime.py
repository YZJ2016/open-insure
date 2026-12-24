"""Tests for M3: OpenAI-Compatible Provider, LocalAgentRuntime, ToolRegistry, Validator, and Workflow Resume."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from pydantic import BaseModel

from openinsure.agents.providers.base import LLMProvider, LLMResponse, LLMToolCall
from openinsure.agents.providers.openai_compatible import OpenAICompatibleProvider
from openinsure.agents.runtime import (
    AgentExecutionStatus,
    AgentRegistry,
    LocalAgentRuntime,
    ToolDefinition,
    ToolRegistry,
    extract_json_object,
    validate_agent_output,
)
from openinsure.config import Settings
from openinsure.services.workflow_engine import execute_workflow, resume_workflow

# ---------------------------------------------------------------------------
# Validator tests
# ---------------------------------------------------------------------------


class _SampleOutput(BaseModel):
    risk_score: int
    confidence: float


class TestResponseValidator:
    def test_extracts_plain_fenced_and_prose_json(self) -> None:
        obj, err = extract_json_object('{"risk_score": 42, "confidence": 0.9}')
        assert err is None
        assert obj == {"risk_score": 42, "confidence": 0.9}

        fenced = 'Sure! Here is the result:\n```json\n{"risk_score": 10}\n```'
        obj2, err2 = extract_json_object(fenced)
        assert err2 is None
        assert obj2 == {"risk_score": 10}

        prose = 'Analysis complete: {"compliant": true, "issues": []} — end.'
        obj3, err3 = extract_json_object(prose)
        assert err3 is None
        assert obj3 == {"compliant": True, "issues": []}

    def test_rejects_invalid_or_missing_fields(self) -> None:
        obj, err = validate_agent_output("not json at all")
        assert obj is None
        assert err is not None

        obj2, err2 = validate_agent_output('{"a": 1}', required_fields=("a", "b"))
        assert obj2 is None
        assert "b" in (err2 or "")

        obj3, err3 = validate_agent_output('{"risk_score": "bad", "confidence": 0.8}', schema_cls=_SampleOutput)
        assert obj3 is None
        assert err3 is not None


# ---------------------------------------------------------------------------
# OpenAI-Compatible Provider tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestOpenAICompatibleProvider:
    async def test_completion_and_json_mode_fallback(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            body = json.loads(request.content.decode())
            if "response_format" in body:
                return httpx.Response(400, json={"error": "response_format unsupported"})
            return httpx.Response(
                200,
                json={
                    "model": "qwen2.5-72b-instruct",
                    "choices": [
                        {"message": {"content": '{"risk_score": 25, "confidence": 0.88}'}, "finish_reason": "stop"}
                    ],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 12},
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = OpenAICompatibleProvider(
                base_url="http://vllm.local:8000/v1",
                model="qwen2.5-72b-instruct",
                http_client=client,
            )
            resp = await provider.complete([{"role": "user", "content": "rate risk"}], json_mode=True)

        assert calls == 2
        assert resp.model == "qwen2.5-72b-instruct"
        assert resp.provider == "openai_compatible"
        assert '"risk_score": 25' in resp.content


# ---------------------------------------------------------------------------
# ToolRegistry RBAC & Idempotency tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestToolRegistry:
    async def test_rbac_and_idempotency(self) -> None:
        reg = ToolRegistry()
        counter = {"n": 0}

        async def _bind_tool(policy_id: str) -> dict[str, Any]:
            counter["n"] += 1
            return {"bound": policy_id, "count": counter["n"]}

        reg.register(
            ToolDefinition(
                name="bind_policy",
                description="Bind a policy",
                parameters={"type": "object", "properties": {"policy_id": {"type": "string"}}},
                handler=_bind_tool,
                required_roles=("underwriter", "cuo"),
                mutating=True,
            )
        )

        # Unauthorized caller blocked
        denied = await reg.execute("bind_policy", {"policy_id": "p1"}, user_roles=["broker"])
        assert denied["ok"] is False
        assert "Permission denied" in denied["error"]

        # Authorized caller executes once; duplicate idempotency_key returns cached result
        first = await reg.execute("bind_policy", {"policy_id": "p1"}, user_roles=["cuo"], idempotency_key="idem-1")
        second = await reg.execute("bind_policy", {"policy_id": "p1"}, user_roles=["cuo"], idempotency_key="idem-1")
        assert first["ok"] is True
        assert first["result"]["count"] == 1
        assert second["result"]["count"] == 1


# ---------------------------------------------------------------------------
# LocalAgentRuntime multi-turn tool loop & validation tests
# ---------------------------------------------------------------------------


class _FakeLLMProvider(LLMProvider):
    def __init__(self, responses: list[LLMResponse], available: bool = True) -> None:
        self._responses = list(responses)
        self._available = available
        self.calls: list[list[dict[str, Any]]] = []

    @property
    def is_available(self) -> bool:
        return self._available

    @property
    def model_name(self) -> str:
        return "deepseek-v3"

    async def complete(
        self,
        messages: list[dict[str, Any]],
        **_kwargs: Any,
    ) -> LLMResponse:
        self.calls.append(list(messages))
        return self._responses.pop(0)


@pytest.mark.asyncio
class TestLocalAgentRuntime:
    async def test_tool_calling_loop_and_structured_output(self) -> None:
        tool_reg = ToolRegistry()
        tool_reg.register(
            ToolDefinition(
                name="search_knowledge",
                description="Search guidelines",
                parameters={"type": "object", "properties": {"query": {"type": "string"}}},
                handler=lambda query: [{"title": "Cyber MFA Rule", "query": query}],
            )
        )

        provider = _FakeLLMProvider(
            [
                LLMResponse(
                    content="",
                    model="deepseek-v3",
                    provider="openai_compatible",
                    tool_calls=[LLMToolCall(id="tc-1", name="search_knowledge", arguments={"query": "MFA"})],
                ),
                LLMResponse(
                    content='{"risk_score": 30, "recommended_premium": 9500, "confidence": 0.91}',
                    model="deepseek-v3",
                    provider="openai_compatible",
                ),
            ]
        )
        runtime = LocalAgentRuntime(provider, registry=AgentRegistry(), tool_registry=tool_reg)
        result = await runtime.invoke("openinsure-underwriting", "Assess Acme Corp")

        assert result["status"] == AgentExecutionStatus.COMPLETED.value
        assert result["source"] == "local_runtime"
        assert result["model"] == "deepseek-v3"
        assert result["confidence"] == pytest.approx(0.91)
        assert len(result["tool_calls_executed"]) == 1
        assert result["tool_calls_executed"][0]["name"] == "search_knowledge"

    async def test_invalid_json_returns_validation_failed(self) -> None:
        provider = _FakeLLMProvider(
            [LLMResponse(content="I cannot format this as JSON", model="deepseek-v3", provider="openai_compatible")]
        )
        runtime = LocalAgentRuntime(provider)
        result = await runtime.invoke("openinsure-submission", "Triage test")

        assert result["status"] == AgentExecutionStatus.VALIDATION_FAILED.value
        assert result["response"]["parse_error"] is True
        assert result["error"]

    async def test_unavailable_provider_returns_model_unavailable(self) -> None:
        provider = _FakeLLMProvider([], available=False)
        runtime = LocalAgentRuntime(provider)
        result = await runtime.invoke("openinsure-submission", "Triage test")

        assert result["status"] == AgentExecutionStatus.MODEL_UNAVAILABLE.value
        assert result["source"] == "fallback"
        assert result["error"]


# ---------------------------------------------------------------------------
# Workflow escalation + checkpoint resume tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestWorkflowCheckpointResume:
    @patch("openinsure.services.workflow_engine.publish_domain_event", new_callable=AsyncMock)
    async def test_escalate_then_approve_resumes_remaining_steps(self, mock_event: AsyncMock) -> None:
        provider = _FakeLLMProvider(
            [
                # Step 1 (orchestration): low confidence -> triggers escalation
                LLMResponse(
                    content='{"processing_path": "complex", "confidence": 0.35}',
                    model="deepseek-v3",
                    provider="openai_compatible",
                ),
                # Resumed Step 2 (assessment): high confidence
                LLMResponse(
                    content='{"coverage_confirmed": true, "initial_reserve": 25000, "confidence": 0.9}',
                    model="deepseek-v3",
                    provider="openai_compatible",
                ),
                # Resumed Step 3 (compliance): compliant
                LLMResponse(
                    content='{"compliant": true, "issues": [], "confidence": 0.95}',
                    model="deepseek-v3",
                    provider="openai_compatible",
                ),
            ]
        )
        runtime = LocalAgentRuntime(provider, registry=AgentRegistry())
        fake_settings = Settings(
            storage_mode="memory", agent_runtime="local", llm_base_url="http://vllm/v1", llm_model="deepseek-v3"
        )

        with (
            patch("openinsure.config.get_settings", return_value=fake_settings),
            patch("openinsure.agents.runtime.get_agent_runtime", return_value=runtime),
        ):
            ex = await execute_workflow("claims_assessment", "clm-resume-1", "claim", {"id": "clm-resume-1"})
            assert ex.status == "escalated"
            assert len(ex.steps_completed) == 1

            resumed = await resume_workflow(
                ex.id,
                decision="approve",
                reviewer="cuo@openinsure.local",
                notes="Approved after manual review",
            )
            assert resumed.status == "completed"
            step_names = [s["name"] for s in resumed.steps_completed]
            assert step_names == ["orchestration", "assessment", "compliance"]
            assert resumed.steps_completed[0]["human_review_approved"] is True

    @patch("openinsure.services.workflow_engine.publish_domain_event", new_callable=AsyncMock)
    async def test_escalate_then_reject_stops_workflow(self, mock_event: AsyncMock) -> None:
        provider = _FakeLLMProvider(
            [
                LLMResponse(
                    content='{"processing_path": "complex", "confidence": 0.2}',
                    model="deepseek-v3",
                    provider="openai_compatible",
                ),
            ]
        )
        runtime = LocalAgentRuntime(provider, registry=AgentRegistry())
        fake_settings = Settings(
            storage_mode="memory", agent_runtime="local", llm_base_url="http://vllm/v1", llm_model="deepseek-v3"
        )

        with (
            patch("openinsure.config.get_settings", return_value=fake_settings),
            patch("openinsure.agents.runtime.get_agent_runtime", return_value=runtime),
        ):
            ex = await execute_workflow("claims_assessment", "clm-reject-1", "claim", {"id": "clm-reject-1"})
            assert ex.status == "escalated"

            rejected = await resume_workflow(
                ex.id,
                decision="reject",
                reviewer="cuo@openinsure.local",
                notes="Insufficient evidence",
            )
            assert rejected.status == "rejected"
            assert len(rejected.steps_completed) == 1
