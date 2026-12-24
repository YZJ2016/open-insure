"""Strict JSON extraction and Pydantic response validation for open-source and cloud LLMs."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

if TYPE_CHECKING:
    from pydantic import BaseModel

_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def extract_json_object(raw_text: str) -> tuple[dict[str, Any] | None, str | None]:
    """Extract a JSON object from raw LLM output (handling markdown fences and prose wrappers)."""
    text = (raw_text or "").strip()
    if not text:
        return None, "Empty model response"

    # 1. Direct JSON parse
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed, None
        return None, f"Expected JSON object, got {type(parsed).__name__}"
    except json.JSONDecodeError:
        pass

    # 2. Markdown ```json ... ``` block
    match = _FENCED_JSON_RE.search(text)
    if match:
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                return parsed, None
        except json.JSONDecodeError:
            pass

    # 3. Outermost { ... } span
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed, None
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON object: {exc.msg}"

    return None, "No valid JSON object found in model output"


def validate_agent_output(
    raw_text: str,
    *,
    required_fields: tuple[str, ...] = (),
    schema_cls: type[BaseModel] | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Parse and validate LLM output against required fields and optional Pydantic schema."""
    parsed, err = extract_json_object(raw_text)
    if err is not None or parsed is None:
        return None, err or "Failed to parse JSON"

    missing = [f for f in required_fields if f not in parsed]
    if missing:
        return None, f"Missing required output fields: {', '.join(missing)}"

    if schema_cls is not None:
        try:
            validated = schema_cls.model_validate(parsed)
            return validated.model_dump(), None
        except ValidationError as exc:
            return None, f"Schema validation failed: {exc.errors()[0]['msg']}"

    return parsed, None
