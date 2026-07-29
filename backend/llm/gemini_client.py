"""
Module 8: LLM Orchestration -- the concrete implementation.

Calls Google's Gemini API via its REST endpoint (kept as a plain httpx
call rather than the google-genai SDK, for consistency with every other
module in this project).

UPDATED: now sends a separate systemInstruction (Module 7's system
prompt -- identical every request) alongside contents (Module 7's user
prompt -- this specific trip's data), instead of one combined string.
This is the real mechanism behind the System/User prompt split, not
just organizational preference -- Gemini's API has a dedicated field
for exactly this distinction.

IMPORTANT: this needs a GEMINI_API_KEY, obtained from
https://aistudio.google.com/ -- NOT the same key as GOOGLE_PLACES_API_KEY,
even though both are Google services.

NOTE ON SCOPE: Gemini also supports a `responseSchema` field for stronger
structural output enforcement than response_mime_type alone (deriving it
from ItineraryOutput.model_json_schema() would be the natural next step).
This was DELIBERATELY deferred -- it can't be tested from this sandbox
(no network access to generativelanguage.googleapis.com), and the
project's real Gemini quota is small enough that debugging an untested
schema-format mismatch live would be wasteful. mime-type enforcement +
Module 9's Pydantic validation + fuzzy fact-checking already provide real
protection; responseSchema is a legitimate future tightening, not a gap
in current safety.
"""

import json
import os

import httpx

from backend.retrieval.common.retry import fetch_json_with_retry
from backend.llm.models import (
    LLMProviderBadResponseError,
    LLMProviderBlockedError,
    LLMProviderConfigError,
)
from backend.llm.provider import LLMProvider

# Model name as a constant, not hardcoded inline -- swapping models later
# is a one-line change. CONFIRMED WORKING as of July 2026: gemini-2.0-flash
# (0/0 quota, shut down), gemini-2.5-flash (404, deprecated for new
# users), and gemini-3-flash (also 404) were all tried and failed before
# gemini-3.5-flash-lite succeeded. This is a live, fast-moving API
# surface -- if this breaks again in the future, check
# https://ai.google.dev/gemini-api/docs/models for the current
# stable/GA model list rather than assuming any model name is still valid.
GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_API_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

REQUEST_TIMEOUT_SECONDS = 30.0  # LLM generation is slow -- much longer
                                 # timeout than our other API calls.
MAX_JSON_REPAIR_ATTEMPTS = 3


class GeminiProvider(LLMProvider):
    def __init__(self, http_client: httpx.AsyncClient | None = None) -> None:
        self._client = http_client or httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT_SECONDS
        )

    async def generate_itinerary(self, system_prompt: str, user_prompt: str) -> dict:
        current_user_prompt = user_prompt
        last_parse_error: Exception | None = None

        # This loop handles SEMANTIC failure (bad JSON), distinct from
        # the TRANSPORT-level retry already happening inside
        # fetch_json_with_retry for each individual _call_gemini call.
        #
        # Notice system_prompt is NEVER modified across retries -- only
        # the user_prompt gets a correction appended. This is a direct
        # benefit of the split: the stable, cacheable half of the prompt
        # stays stable even during error recovery.
        api_key = self._get_api_key()

        for attempt in range(1, MAX_JSON_REPAIR_ATTEMPTS + 1):
            raw_payload = await self._call_gemini(system_prompt, current_user_prompt, api_key)
            text = self._extract_text(raw_payload)

            try:
                return json.loads(text)
            except json.JSONDecodeError as exc:
                last_parse_error = exc
                if attempt < MAX_JSON_REPAIR_ATTEMPTS:
                    current_user_prompt = self._build_repair_prompt(
                        original_user_prompt=user_prompt, bad_output=text, error=exc
                    )

        raise LLMProviderBadResponseError(
            f"Model did not return valid JSON after {MAX_JSON_REPAIR_ATTEMPTS} "
            f"attempts. Last error: {last_parse_error}"
        )

    async def _call_gemini(self, system_prompt: str, user_prompt: str, api_key: str) -> dict:
        url = GEMINI_API_URL_TEMPLATE.format(model=GEMINI_MODEL)

        async def perform_request() -> httpx.Response:
            return await self._client.post(
                url,
                params={"key": api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": user_prompt}]}],
                    "generationConfig": {
                        "response_mime_type": "application/json",
                        "temperature": 0.7,
                    },
                },
            )

        return await fetch_json_with_retry(perform_request)

    def _extract_text(self, raw_payload: dict) -> str:
        candidates = raw_payload.get("candidates")
        if not candidates:
            block_reason = raw_payload.get("promptFeedback", {}).get(
                "blockReason", "unknown"
            )
            raise LLMProviderBlockedError(
                f"Gemini returned no candidates -- likely blocked by "
                f"safety filters. Reason: {block_reason}"
            )

        try:
            return candidates[0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise LLMProviderBadResponseError(
                f"Unexpected Gemini response shape: {exc}"
            ) from exc

    def _build_repair_prompt(
        self, original_user_prompt: str, bad_output: str, error: json.JSONDecodeError
    ) -> str:
        return (
            f"{original_user_prompt}\n\n"
            f"--- IMPORTANT CORRECTION NEEDED ---\n"
            f"Your previous response was NOT valid JSON. The parser error was: "
            f"{error}\n"
            f"Your previous (invalid) response began with:\n{bad_output[:500]}\n\n"
            f"Return ONLY a single valid JSON object matching the schema "
            f"described in your instructions. No markdown code fences, no "
            f"explanation text, no preamble -- valid JSON only."
        )

    def _get_api_key(self) -> str:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise LLMProviderConfigError(
                "GEMINI_API_KEY environment variable is not set. Get one "
                "from https://aistudio.google.com/ -- this is a DIFFERENT "
                "key from GOOGLE_PLACES_API_KEY."
            )
        return api_key

    async def aclose(self) -> None:
        await self._client.aclose()
