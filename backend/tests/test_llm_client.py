"""
Unit tests for the LLM client wrapper using a mocked Anthropic SDK --
no real API key or network call required. Exercises the parts that
matter most for reliability: structured-output validation, the
corrective retry on malformed output, and graceful failure when the
API key is missing or the provider is persistently unavailable.
"""
from types import SimpleNamespace
from unittest.mock import patch

import anthropic
import pytest
from pydantic import BaseModel

from app.core.exceptions import LLMError


class _DummySchema(BaseModel):
    value: str


def _tool_use_response(tool_name: str, input_dict: dict):
    block = SimpleNamespace(type="tool_use", name=tool_name, input=input_dict)
    return SimpleNamespace(content=[block])


def test_raises_llm_error_when_api_key_missing(monkeypatch):
    from app.core import llm_client

    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "")
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
        llm_client.call_structured(
            model="claude-sonnet-5",
            system_prompt="sys",
            user_prompt="user",
            tool_name="t",
            tool_description="d",
            input_schema=_DummySchema.model_json_schema(),
            response_model=_DummySchema,
        )


def test_successful_structured_call(monkeypatch):
    from app.core import llm_client

    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "fake-key")

    with patch.object(llm_client, "_invoke_tool", return_value={"value": "hello"}) as mock_invoke:
        result = llm_client.call_structured(
            model="claude-sonnet-5",
            system_prompt="sys",
            user_prompt="user",
            tool_name="t",
            tool_description="d",
            input_schema=_DummySchema.model_json_schema(),
            response_model=_DummySchema,
        )
    assert result.value == "hello"
    assert mock_invoke.call_count == 1


def test_corrective_retry_on_invalid_output(monkeypatch):
    from app.core import llm_client

    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "fake-key")
    monkeypatch.setattr(llm_client.settings, "llm_max_retries", 1)

    calls = [{"wrong_field": 1}, {"value": "corrected"}]

    with patch.object(llm_client, "_invoke_tool", side_effect=calls) as mock_invoke:
        result = llm_client.call_structured(
            model="claude-sonnet-5",
            system_prompt="sys",
            user_prompt="user",
            tool_name="t",
            tool_description="d",
            input_schema=_DummySchema.model_json_schema(),
            response_model=_DummySchema,
        )
    assert result.value == "corrected"
    assert mock_invoke.call_count == 2


def test_raises_after_exhausting_retries_on_persistent_invalid_output(monkeypatch):
    from app.core import llm_client

    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "fake-key")
    monkeypatch.setattr(llm_client.settings, "llm_max_retries", 1)

    with patch.object(llm_client, "_invoke_tool", return_value={"wrong_field": 1}) as mock_invoke:
        with pytest.raises(LLMError, match="did not produce valid output"):
            llm_client.call_structured(
                model="claude-sonnet-5",
                system_prompt="sys",
                user_prompt="user",
                tool_name="t",
                tool_description="d",
                input_schema=_DummySchema.model_json_schema(),
                response_model=_DummySchema,
            )
    assert mock_invoke.call_count == 2  # initial + 1 retry


def test_retries_then_raises_on_persistent_transient_api_error(monkeypatch):
    from app.core import llm_client

    monkeypatch.setattr(llm_client.settings, "anthropic_api_key", "fake-key")
    monkeypatch.setattr(llm_client.settings, "llm_max_retries", 1)
    monkeypatch.setattr(llm_client.time, "sleep", lambda *_: None)

    timeout_error = anthropic.APITimeoutError(request=SimpleNamespace())

    with patch.object(llm_client, "_invoke_tool", side_effect=timeout_error) as mock_invoke:
        with pytest.raises(LLMError, match="did not produce valid output"):
            llm_client.call_structured(
                model="claude-sonnet-5",
                system_prompt="sys",
                user_prompt="user",
                tool_name="t",
                tool_description="d",
                input_schema=_DummySchema.model_json_schema(),
                response_model=_DummySchema,
            )
    assert mock_invoke.call_count == 2
