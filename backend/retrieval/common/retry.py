"""
Shared HTTP retry-with-backoff utility.

Extracted here specifically because Module 4 (Places) needs the exact
same retry logic Module 3 (Weather) already implemented inline. This is
the "second use case" that justifies extraction -- per our own earlier
rule ("don't abstract until you have a second use case"), Module 2's
keyword dictionary was NOT extracted into a class hierarchy because there
was only one use case at the time. Now there are two (soon three, for
Restaurants), so pulling this out is the right call, not premature.

Deliberately NOT retrofitted into Module 3's open_meteo_client.py --
that module already works and is verified. Refactoring working, tested
code purely for symmetry is unnecessary churn; new modules use the shared
helper going forward, and Weather can be migrated later in a dedicated,
low-risk cleanup pass if desired.
"""

import asyncio
import time
from typing import Awaitable, Callable

import httpx


class RetryExhaustedError(Exception):
    """Raised when all retry attempts are used up without success."""


class NonRetryableRequestError(Exception):
    """
    Raised immediately (no retry) for client errors (4xx) -- retrying a
    malformed or rejected request will never succeed on attempt 2.
    """


class CircuitOpenError(Exception):
    """
    Raised immediately, without even attempting a request, when a
    service's circuit breaker is open -- i.e. it has failed enough
    consecutive times recently that we've stopped trying it for a
    cooldown period. This is distinct from RetryExhaustedError: that
    means "we tried and it kept failing just now"; this means "we
    already know it's failing and didn't bother trying again yet."
    """


class CircuitBreaker:
    """
    Per-service failure tracking. After `failure_threshold` consecutive
    failures, the circuit "opens" and every call fails immediately
    (CircuitOpenError) for `cooldown_seconds`, instead of running the
    full retry-with-backoff sequence against a service that's already
    known to be down. After the cooldown elapses, the next call is
    allowed through as a "trial" -- if it succeeds, the circuit closes
    again; if it fails, the cooldown restarts.

    Why this matters: without a circuit breaker, EVERY incoming request
    to a degraded service independently runs its own full retry
    sequence (3 attempts, exponential backoff) -- multiplying load on an
    already-struggling service and making every affected user wait
    through a doomed retry loop instead of failing fast.
    """

    def __init__(
        self,
        failure_threshold: int = 3,
        cooldown_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._failure_threshold = failure_threshold
        self._cooldown_seconds = cooldown_seconds
        self._clock = clock
        self._consecutive_failures = 0
        self._opened_at: float | None = None

    def is_open(self) -> bool:
        if self._opened_at is None:
            return False
        if self._clock() - self._opened_at >= self._cooldown_seconds:
            # Cooldown elapsed -- allow a single trial request through
            # (this is sometimes called the "half-open" state).
            self._opened_at = None
            self._consecutive_failures = 0
            return False
        return True

    def record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._failure_threshold and self._opened_at is None:
            self._opened_at = self._clock()

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._opened_at = None


# One breaker per named service, shared across all calls to that service
# within this process -- a module-level registry, same pattern as the
# in-memory cache/repository singletons in the orchestrator.
_circuit_breakers: dict[str, CircuitBreaker] = {}


def get_circuit_breaker(service_name: str) -> CircuitBreaker:
    if service_name not in _circuit_breakers:
        _circuit_breakers[service_name] = CircuitBreaker()
    return _circuit_breakers[service_name]


async def fetch_json_with_retry(
    perform_request: Callable[[], Awaitable[httpx.Response]],
    max_retries: int = 3,
    base_backoff_seconds: float = 1.0,
    service_name: str | None = None,
) -> dict:
    """
    Calls `perform_request` (a zero-argument async callable that performs
    ONE HTTP call and returns the httpx.Response) up to `max_retries`
    times, with exponential backoff between attempts. Returns the parsed
    JSON body on success.

    `service_name` is optional and backward-compatible -- existing call
    sites that don't pass it behave exactly as before (no circuit
    breaker). Passing a name (e.g. "gemini", "google_places") enables
    fail-fast behavior for that specific service once it's been failing
    consistently.
    """
    breaker = get_circuit_breaker(service_name) if service_name else None

    if breaker is not None and breaker.is_open():
        raise CircuitOpenError(
            f"Circuit breaker open for {service_name!r} -- failing fast "
            f"without attempting a request. Will retry after cooldown."
        )

    last_error: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            response = await perform_request()
            response.raise_for_status()
            if breaker is not None:
                breaker.record_success()
            return response.json()
        except httpx.TimeoutException as exc:
            last_error = exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            # 429 (Too Many Requests) is fundamentally different from
            # other 4xx errors: it doesn't mean the request was wrong, it
            # means "you're going too fast, slow down and retry" -- the
            # HTTP spec itself gives this status code a "try again later"
            # meaning. Treating it the same as a 400 (malformed request)
            # or 404 (not found) was a real bug, found via an actual
            # rate-limit response from the Gemini API -- those genuinely
            # should never be retried, but 429 absolutely should be.
            if status_code == 429 or status_code >= 500:
                last_error = exc
            else:
                raise NonRetryableRequestError(
                    f"Request rejected: {status_code} "
                    f"{exc.response.text[:200]}"
                ) from exc

        if attempt < max_retries:
            await asyncio.sleep(base_backoff_seconds * (2 ** (attempt - 1)))

    if breaker is not None:
        breaker.record_failure()

    raise RetryExhaustedError(
        f"Failed after {max_retries} attempts: {last_error}"
    )
