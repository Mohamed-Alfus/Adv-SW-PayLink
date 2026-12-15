
import pytest

from app.payment_processing.idempotency import (
    IdempotencyStore,
    IdempotencyConflict,
)


def test_first_request_creates_payment():
    store = IdempotencyStore()
    calls = []

    def factory():
        calls.append(1)
        return {"payment_id": "PAY-001"}

    payment, duplicate = store.execute(
        customer_id="customer-1",
        key="request-001",
        request={"amount": "100.00"},
        payment_factory=factory,
    )

    assert payment["payment_id"] == "PAY-001"
    assert duplicate is False
    assert len(calls) == 1


def test_duplicate_request_returns_same_payment():
    store = IdempotencyStore()

    def factory():
        return {"payment_id": "PAY-001"}

    first, duplicate1 = store.execute(
        "customer-1",
        "request-001",
        {"amount": "100.00"},
        factory,
    )

    second, duplicate2 = store.execute(
        "customer-1",
        "request-001",
        {"amount": "100.00"},
        factory,
    )

    assert first is second
    assert duplicate1 is False
    assert duplicate2 is True


def test_same_key_with_different_request_is_rejected():
    store = IdempotencyStore()

    store.execute(
        "customer-1",
        "request-001",
        {"amount": "100.00"},
        lambda: {"payment_id": "PAY-001"},
    )

    with pytest.raises(IdempotencyConflict):
        store.execute(
            "customer-1",
            "request-001",
            {"amount": "200.00"},
            lambda: {"payment_id": "PAY-002"},
        )


def test_different_customers_can_use_same_key():
    store = IdempotencyStore()

    first, _ = store.execute(
        "customer-1",
        "same-key",
        {"amount": "100.00"},
        lambda: {"payment_id": "PAY-001"},
    )

    second, duplicate = store.execute(
        "customer-2",
        "same-key",
        {"amount": "100.00"},
        lambda: {"payment_id": "PAY-002"},
    )

    assert first != second
    assert duplicate is False


def test_missing_idempotency_key_is_rejected():
    store = IdempotencyStore()

    with pytest.raises(ValueError):
        store.execute(
            "customer-1",
            "",
            {"amount": "100.00"},
            lambda: {"payment_id": "PAY-001"},
        )
