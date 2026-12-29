"""Pure unit tests — no DB, no broker."""

from datetime import UTC, datetime

from app.broker.publisher import BrokerPublisher
from app.services.schedule_service import compute_next_run_at
from app.workers.runtime import WorkerRuntime


def test_cron_next_run_is_future():
    nxt = compute_next_run_at("cron", None, "*/5 * * * *", "UTC")
    assert nxt is not None and nxt > datetime.now(UTC)


def test_once_next_run_passthrough():
    run_at = datetime(2030, 1, 1, tzinfo=UTC)
    nxt = compute_next_run_at("once", run_at, None, "UTC")
    assert nxt == run_at


def test_invalid_timezone_rejected():
    import pytest

    with pytest.raises(Exception):  # noqa: B017 - ZoneInfo raises ZoneInfoNotFoundError
        compute_next_run_at("cron", None, "* * * * *", "Mars/Olympus")


def test_mq_priority_mapping():
    # Job priority 1 (highest) -> MQ 9, 10 (lowest) -> MQ 0
    assert BrokerPublisher._to_mq_priority(1) == 9
    assert BrokerPublisher._to_mq_priority(5) == 5
    assert BrokerPublisher._to_mq_priority(10) == 0
    assert BrokerPublisher._to_mq_priority(0) == 10  # clamped to max-priority
    assert BrokerPublisher._to_mq_priority(99) == 0  # clamped


def test_retry_delay_exponential_backoff():
    class FakeJob:
        retry_delay_seconds = 10

    rt = WorkerRuntime.__new__(WorkerRuntime)
    assert rt._retry_delay(FakeJob(), 1) == 10
    assert rt._retry_delay(FakeJob(), 2) == 20
    assert rt._retry_delay(FakeJob(), 3) == 40


def test_retry_delay_capped():
    from app.core.config import get_settings

    class FakeJob:
        retry_delay_seconds = 100000

    rt = WorkerRuntime.__new__(WorkerRuntime)
    assert rt._retry_delay(FakeJob(), 10) == get_settings().max_retry_delay_seconds


def test_retry_delay_zero_means_immediate():
    class FakeJob:
        retry_delay_seconds = 0

    rt = WorkerRuntime.__new__(WorkerRuntime)
    assert rt._retry_delay(FakeJob(), 5) == 0


def test_timezone_aware_now():
    assert datetime.now(UTC).tzinfo is not None
