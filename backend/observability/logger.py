"""
Module 12: Observability.

Structured JSON logging with a trace ID that follows one request through
every pipeline stage, plus a context manager for timing how long each
stage took. This is what turns "something went wrong somewhere" into
"here's the exact stage, exact timing, and exact trace ID to search logs
for."
"""

import contextvars
import json
import logging
import time
import uuid
from contextlib import contextmanager

# contextvars, not a plain global variable or module-level dict: in an
# async system, multiple requests' code can interleave on the same
# thread. A global variable would leak one request's trace ID into
# another's logs. contextvars gives each concurrent execution context
# (each asyncio task) its own isolated value automatically.
_trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "trace_id", default="no-trace-id"
)


def new_trace_id() -> str:
    """Call once per incoming request, at the very start of the pipeline."""
    trace_id = str(uuid.uuid4())
    _trace_id_var.set(trace_id)
    return trace_id


def get_trace_id() -> str:
    return _trace_id_var.get()


class _JsonFormatter(logging.Formatter):
    """
    Renders each log record as a single JSON line -- structured, so a
    real log aggregator (or just `grep` + `jq`) can filter/query by
    trace_id, stage, or duration, unlike free-text log lines.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "trace_id": get_trace_id(),
            "message": record.getMessage(),
        }
        # Any extra fields passed via logger.info(..., extra={...}) get
        # merged in -- this is how stage/duration_ms end up in the output.
        for key, value in record.__dict__.get("extra_fields", {}).items():
            payload[key] = value
        return json.dumps(payload)


def get_logger(name: str = "travel_planner") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:  # avoid duplicate handlers on repeated calls
        handler = logging.StreamHandler()
        handler.setFormatter(_JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


_logger = get_logger()


@contextmanager
def log_stage_duration(stage_name: str):
    """
    Wrap any pipeline stage with this to get automatic start/end/duration
    logging under the current trace_id:

        with log_stage_duration("weather_retrieval"):
            summary = await provider.get_forecast(...)

    Logs on both success and failure (the `finally` runs either way) --
    a stage that raised an exception still gets its duration logged,
    which is exactly the case you most want timing data for.
    """
    start = time.monotonic()
    _logger.info(
        f"Starting stage: {stage_name}",
        extra={"extra_fields": {"stage": stage_name, "event": "start"}},
    )
    try:
        yield
    finally:
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        _logger.info(
            f"Finished stage: {stage_name} ({duration_ms}ms)",
            extra={"extra_fields": {
                "stage": stage_name, "event": "end", "duration_ms": duration_ms,
            }},
        )
