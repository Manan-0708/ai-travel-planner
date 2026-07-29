"""
Unit tests for GeminiProvider using a fake HTTP client. Same philosophy
as every other provider test in this project: prove the logic (JSON
parsing, self-correction retry, blocked-content handling, config errors)
without a single real network call or real API key.
"""

import json

import pytest

from backend.llm.gemini_client import GeminiProvider
from backend.llm.models import (
    LLMProviderBadResponseError,
    LLMProviderBlockedError,
    LLMProviderConfigError,
)


class FakeResponse:
    def __init__(self, json_data: dict, status_code: int = 200):
        self._json_data = json_data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx

            raise httpx.HTTPStatusError("error", request=None, response=self)  # type: ignore

    def json(self):
        return self._json_data


def _gemini_payload(text: str) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


class FakeHttpClient:
    """
    Returns a pre-set SEQUENCE of responses, one per call -- needed here
    (unlike earlier fakes) because the self-correction retry loop makes
    MULTIPLE calls with DIFFERENT expected responses (first bad, then
    good), not the same response every time.
    """

    def __init__(self, responses: list[dict]):
        self._responses = responses
        self.call_count = 0
        self.captured_request_bodies: list[dict] = []

    async def post(self, url: str, params: dict, json: dict):
        self.captured_request_bodies.append(json)
        response = self._responses[self.call_count]
        self.call_count += 1
        return FakeResponse(response)


@pytest.mark.asyncio
async def test_generate_itinerary_returns_parsed_json_on_first_success(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    valid_json_text = json.dumps({"destination": "Manali", "num_days": 2})
    fake_client = FakeHttpClient([_gemini_payload(valid_json_text)])
    provider = GeminiProvider(http_client=fake_client)  # type: ignore[arg-type]

    result = await provider.generate_itinerary("some system prompt", "some user prompt")

    assert result == {"destination": "Manali", "num_days": 2}
    assert fake_client.call_count == 1  # succeeded first try, no retry needed


@pytest.mark.asyncio
async def test_self_correction_retry_recovers_from_malformed_json(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    malformed_text = "{destination: Manali, this is not valid json"
    valid_text = json.dumps({"destination": "Manali"})

    fake_client = FakeHttpClient([
        _gemini_payload(malformed_text),  # first attempt: bad JSON
        _gemini_payload(valid_text),      # second attempt (after repair prompt): good
    ])
    provider = GeminiProvider(http_client=fake_client)  # type: ignore[arg-type]

    result = await provider.generate_itinerary("some system prompt", "some user prompt")

    assert result == {"destination": "Manali"}
    assert fake_client.call_count == 2  # proves the retry loop actually ran


@pytest.mark.asyncio
async def test_raises_bad_response_error_after_exhausting_repair_attempts(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    always_malformed = "not json at all, ever"
    fake_client = FakeHttpClient([_gemini_payload(always_malformed)] * 5)
    provider = GeminiProvider(http_client=fake_client)  # type: ignore[arg-type]

    with pytest.raises(LLMProviderBadResponseError):
        await provider.generate_itinerary("some system prompt", "some user prompt")


@pytest.mark.asyncio
async def test_blocked_content_raises_distinct_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    blocked_response = {"candidates": [], "promptFeedback": {"blockReason": "SAFETY"}}
    fake_client = FakeHttpClient([blocked_response])
    provider = GeminiProvider(http_client=fake_client)  # type: ignore[arg-type]

    with pytest.raises(LLMProviderBlockedError):
        await provider.generate_itinerary("some system prompt", "some user prompt")


@pytest.mark.asyncio
async def test_missing_api_key_raises_config_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    fake_client = FakeHttpClient([_gemini_payload("{}")])
    provider = GeminiProvider(http_client=fake_client)  # type: ignore[arg-type]

    with pytest.raises(LLMProviderConfigError):
        await provider.generate_itinerary("some system prompt", "some user prompt")


@pytest.mark.asyncio
async def test_system_and_user_prompts_are_sent_as_separate_fields(monkeypatch):
    """
    The core behavioral change: system_prompt must go in systemInstruction,
    user_prompt must go in contents -- NOT concatenated into one string.
    """
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    valid_json_text = json.dumps({"destination": "Manali"})
    fake_client = FakeHttpClient([_gemini_payload(valid_json_text)])
    provider = GeminiProvider(http_client=fake_client)  # type: ignore[arg-type]

    await provider.generate_itinerary("SYSTEM_MARKER_TEXT", "USER_MARKER_TEXT")

    sent_body = fake_client.captured_request_bodies[0]
    assert sent_body["systemInstruction"]["parts"][0]["text"] == "SYSTEM_MARKER_TEXT"
    assert sent_body["contents"][0]["parts"][0]["text"] == "USER_MARKER_TEXT"
    # And they must NOT be mashed together into a single field:
    assert "SYSTEM_MARKER_TEXT" not in sent_body["contents"][0]["parts"][0]["text"]


@pytest.mark.asyncio
async def test_system_prompt_stays_unchanged_across_repair_retries(monkeypatch):
    """
    Only the user prompt should get a correction appended during the
    self-correction retry loop -- the system prompt (the stable,
    cacheable half) must be identical on every attempt.
    """
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    malformed_text = "not valid json"
    valid_text = json.dumps({"destination": "Manali"})
    fake_client = FakeHttpClient([
        _gemini_payload(malformed_text),
        _gemini_payload(valid_text),
    ])
    provider = GeminiProvider(http_client=fake_client)  # type: ignore[arg-type]

    await provider.generate_itinerary("STABLE_SYSTEM_PROMPT", "original user prompt")

    first_call_system = fake_client.captured_request_bodies[0]["systemInstruction"]["parts"][0]["text"]
    second_call_system = fake_client.captured_request_bodies[1]["systemInstruction"]["parts"][0]["text"]

    assert first_call_system == second_call_system == "STABLE_SYSTEM_PROMPT"
