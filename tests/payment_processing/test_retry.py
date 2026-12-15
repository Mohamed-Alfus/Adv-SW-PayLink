
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.payment_processing.retry import (
    RetryCommand,
    RETRY_DELAYS,
    MAX_RETRIES,
)


class FakeEngine:
    def __init__(self):
        self.results = []

    def recover_unknown(self, payment, result):
        self.results.append((payment, result))


def make_payment():
    return SimpleNamespace(
        status="Unknown",
        retry_count=0,
        next_retry_at=None,
    )


def test_retry_completed_payment():
    payment = make_payment()
    engine = FakeEngine()

    command = RetryCommand(
        payment,
        lambda p: "COMPLETED",
        engine,
    )

    result = command.execute()

    assert result == "COMPLETED"
    assert engine.results == [(payment, True)]


def test_retry_failed_payment():
    payment = make_payment()
    engine = FakeEngine()

    command = RetryCommand(
        payment,
        lambda p: "FAILED",
        engine,
    )

    result = command.execute()

    assert result == "FAILED"
    assert engine.results == [(payment, False)]


def test_unknown_result_increases_retry_count():
    payment = make_payment()
    engine = FakeEngine()

    command = RetryCommand(
        payment,
        lambda p: "UNKNOWN",
        engine,
    )

    result = command.execute()

    assert result == "UNKNOWN"
    assert payment.retry_count == 1
    assert payment.next_retry_at is not None



def test_retry_uses_expected_delay_after_first_unknown():
    payment = make_payment()
    engine = FakeEngine()

    command = RetryCommand(
        payment,
        lambda p: "UNKNOWN",
        engine,
    )

    before = datetime.now(UTC)
    command.execute()
    after = datetime.now(UTC)

    expected_min = before + timedelta(minutes=1)
    expected_max = after + timedelta(minutes=1)

    assert expected_min <= payment.next_retry_at <= expected_max


def test_retry_not_due():
    payment = make_payment()
    payment.next_retry_at = datetime.now(UTC) + timedelta(minutes=10)

    command = RetryCommand(
        payment,
        lambda p: pytest.fail("Status checker should not be called"),
        FakeEngine(),
    )

    assert command.execute() == "NOT_DUE"


def test_maximum_retries_requires_reconciliation():
    payment = make_payment()
    payment.retry_count = MAX_RETRIES
    engine = FakeEngine()

    command = RetryCommand(
        payment,
        lambda p: "UNKNOWN",
        engine,
    )

    assert command.execute() == "RECONCILIATION_REQUIRED"
    assert engine.results == []


def test_third_unknown_requires_reconciliation():
    payment = make_payment()
    payment.retry_count = MAX_RETRIES - 1

    command = RetryCommand(
        payment,
        lambda p: "UNKNOWN",
        FakeEngine(),
    )

    result = command.execute()

    assert result == "RECONCILIATION_REQUIRED"
    assert payment.retry_count == MAX_RETRIES
    assert payment.next_retry_at is None


def test_invalid_status_is_rejected():
    payment = make_payment()

    command = RetryCommand(
        payment,
        lambda p: "INVALID",
        FakeEngine(),
    )

    with pytest.raises(ValueError, match="Invalid biller status"):
        command.execute()


def test_non_unknown_payment_cannot_be_retried():
    payment = make_payment()
    payment.status = "Completed"

    command = RetryCommand(
        payment,
        lambda p: "UNKNOWN",
        FakeEngine(),
    )

    with pytest.raises(ValueError, match="Only Unknown payments"):
        command.execute()
