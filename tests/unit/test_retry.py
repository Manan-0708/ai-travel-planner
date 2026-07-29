"""
Unit tests for fetch_json_with_retry. Previously this shared helper had
no direct test coverage of its own -- only indirect coverage through the
modules that use it. Adding direct tests now, specifically to lock in a
real bug fix: 429 (rate limit) responses were being treated as permanent
failures instead of being retried.
"""

import httpx
import pytest

from backend.retrieval.common.retry import (
    NonRetryableRequestError,
    RetryExhaustedError,
    fetch_json_with_retry,
)


class FakeResponse:
    def __init__(self, json_data: dict, status_code: int = 200):
        self._json_data = json_data
        self.status_code = status_code
        self.text = str(json_data)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("error", request=None, response=self)  # type: ignore

    def json(self):
        return self._json_data


@pytest.mark.asyncio
async def test_429_is_retried_not_treated_as_permanent_failure():
    """
    Regression test for a real bug found via a live Gemini API call:
    a 429 response was being raised immediately as NonRetryableRequestError
    instead of being retried with backoff, even though 429 specifically
    means "slow down and try again," not "this request is invalid."
    """
    call_count = 0

    async def perform_request():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            return FakeResponse({}, status_code=429)
        return FakeResponse({"ok": True}, status_code=200)

    result = await fetch_json_with_retry(
        perform_request, max_retries=3, base_backoff_seconds=0.01
    )

    assert result == {"ok": True}
    assert call_count == 3  # proves it actually retried twice before succeeding


@pytest.mark.asyncio
async def test_400_is_still_treated_as_permanent_non_retryable():
    """
    Make sure fixing the 429 case didn't accidentally make ALL 4xx errors
    retryable -- a genuinely malformed request (400) should still fail
    immediately, since retrying it would never succeed.
    """
    call_count = 0

    async def perform_request():
        nonlocal call_count
        call_count += 1
        return FakeResponse({}, status_code=400)

    with pytest.raises(NonRetryableRequestError):
        await fetch_json_with_retry(perform_request, max_retries=3, base_backoff_seconds=0.01)

    assert call_count == 1  # must NOT have retried


@pytest.mark.asyncio
async def test_exhausting_retries_on_persistent_429_raises_retry_exhausted():
    async def perform_request():
        return FakeResponse({}, status_code=429)

    with pytest.raises(RetryExhaustedError):
        await fetch_json_with_retry(perform_request, max_retries=2, base_backoff_seconds=0.01)
