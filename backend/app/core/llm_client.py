"""
Isolated wrapper around the Anthropic API. Every other module that
needs the LLM goes through `call_structured` here -- no other file
imports the `anthropic` package directly. This keeps the "LLM
integration must be isolated" requirement real rather than aspirational,
and gives us exactly one place to change if we ever switch providers.

Structured output strategy: rather than asking the model to "return
JSON" in prose (unreliable -- it can wrap it in markdown, add prose
before/after, or produce near-valid JSON), we force a single tool call
whose `input_schema` *is* the JSON schema we want. Anthropic's tool-use
mechanism guarantees the response is schema-shaped JSON; Pydantic then
does the final semantic validation (types, required fields, enum
membership) that a raw JSON schema can't express.

Failure handling: a validation failure triggers one corrective retry
that tells the model exactly what was wrong. Transient network/API
failures get exponential-backoff retries up to settings.llm_max_retries.
If every attempt is exhausted, we raise LLMError -- callers decide
whether to fail the request or fall back to deterministic-only scoring.
"""
import time
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.core.exceptions import LLMError

T = TypeVar("T", bound=BaseModel)

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(
            api_key=settings.anthropic_api_key,
            timeout=settings.llm_timeout_seconds,
        )
    return _client


def call_structured(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    tool_name: str,
    tool_description: str,
    input_schema: dict[str, Any],
    response_model: type[T],
    max_tokens: int = 4096,
) -> T:
    """Call Claude with a forced single tool call and validate the result
    against `response_model`. Returns a validated instance of
    `response_model`, or raises LLMError if the model/API cannot produce
    valid output within the configured retry budget."""
    if not settings.anthropic_api_key:
        raise LLMError(
            "ANTHROPIC_API_KEY is not configured. Set it in backend/.env "
            "(see .env.example) to enable AI-powered extraction and matching."
        )

    prompt_for_attempt = user_prompt
    last_error: Exception | None = None
    total_attempts = settings.llm_max_retries + 1

    for attempt in range(total_attempts):
        try:
            raw_output = _invoke_tool(
                model=model,
                system_prompt=system_prompt,
                user_prompt=prompt_for_attempt,
                tool_name=tool_name,
                tool_description=tool_description,
                input_schema=input_schema,
                max_tokens=max_tokens,
            )
        except (
            anthropic.APITimeoutError,
            anthropic.APIConnectionError,
            anthropic.RateLimitError,
            anthropic.InternalServerError,
        ) as exc:
            last_error = exc
            if attempt < total_attempts - 1:
                time.sleep(min(2**attempt, 8))
            continue
        except anthropic.APIStatusError as exc:
            # Non-retryable client errors (bad request, auth, etc.)
            raise LLMError(f"Anthropic API rejected the request: {exc}") from exc

        try:
            return response_model.model_validate(raw_output)
        except ValidationError as exc:
            last_error = exc
            prompt_for_attempt = (
                f"{user_prompt}\n\n"
                f"Your previous response failed schema validation with this error:\n"
                f"{exc}\n\n"
                f"Call the tool again with corrected output that strictly matches the schema."
            )
            continue

    raise LLMError(
        f"LLM call did not produce valid output after {total_attempts} attempt(s): {last_error}"
    )


def _invoke_tool(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    tool_name: str,
    tool_description: str,
    input_schema: dict[str, Any],
    max_tokens: int,
) -> dict[str, Any]:
    client = _get_client()
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        temperature=0,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
        tools=[
            {
                "name": tool_name,
                "description": tool_description,
                "input_schema": input_schema,
            }
        ],
        tool_choice={"type": "tool", "name": tool_name},
    )

    for block in response.content:
        if block.type == "tool_use" and block.name == tool_name:
            return block.input

    raise LLMError("LLM response did not include the expected structured tool call.")
