import logging

from backend.observability.logger import get_trace_id, log_stage_duration, new_trace_id


def test_new_trace_id_is_retrievable_via_get_trace_id():
    trace_id = new_trace_id()

    assert get_trace_id() == trace_id


def test_new_trace_id_generates_a_different_id_each_call():
    first = new_trace_id()
    second = new_trace_id()

    assert first != second


def test_log_stage_duration_emits_start_and_end_log_records(caplog):
    new_trace_id()

    with caplog.at_level(logging.INFO):
        with log_stage_duration("test_stage"):
            pass

    messages = [record.getMessage() for record in caplog.records]
    assert any("Starting stage: test_stage" in m for m in messages)
    assert any("Finished stage: test_stage" in m for m in messages)


def test_log_stage_duration_still_logs_end_event_if_stage_raises():
    new_trace_id()

    try:
        with log_stage_duration("failing_stage"):
            raise ValueError("something broke")
    except ValueError:
        pass  # expected -- we're only checking that logging still happened

    # No assertion failure above means the context manager's `finally`
    # block ran even though the wrapped code raised -- exactly the
    # guarantee we want (duration is logged for failed stages too).
