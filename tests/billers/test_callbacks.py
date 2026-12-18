"""TopUpNet callbacks: FR-14 and hard case 6 (callback twice with "success")."""

import threading
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.billers.callbacks import (
    CallbackHandler,
    TopUpNetCallback,
    build_callbacks_router,
)
from app.payment_processing.models import Payment
from app.wallet.ledger import EntryType


@pytest.fixture()
def topup(env):
    """A TopUpNet payment that was accepted and is waiting for the callback."""
    engine, audit, wallet, customer = env
    payment = Payment(
        customer_id=customer.id,
        service_id="MOBILE",
        amount=Decimal("100.00"),
        fee=Decimal("1.50"),
        request_fields={"phone_number": "01012345678"},
    )
    engine.process_with_biller(payment)
    assert payment.status == "SentToBiller"
    handler = CallbackHandler(engine, {payment.id: payment}.get)
    return engine, audit, wallet, payment, handler


def cb(payment, result="success") -> TopUpNetCallback:
    return TopUpNetCallback(reference=payment.id, result=result, topupnet_ref="TN-000001")


def charges(wallet) -> int:
    return sum(1 for e in wallet.entries if e.entry_type == EntryType.CHARGE)


def test_success_callback_completes_the_payment(topup) -> None:
    _, _, wallet, payment, handler = topup
    record = handler.handle(cb(payment))
    assert payment.status == "Completed"
    assert not record.ignored
    assert wallet.available == Decimal("398.50")
    assert wallet.held == Decimal("0.00")


# Hard case 6
def test_second_success_callback_is_ignored_and_logged(topup) -> None:
    _, audit, wallet, payment, handler = topup
    handler.handle(cb(payment))
    second = handler.handle(cb(payment))

    assert payment.status == "Completed"
    assert charges(wallet) == 1  # completes once, money moved once
    assert second.ignored and not second.flagged_for_support
    assert any(r.action == "BILLER_CALLBACK_IGNORED" for r in audit.for_entity(payment.id))


def test_two_callbacks_at_the_same_moment_apply_once(topup) -> None:
    _, _, wallet, payment, handler = topup
    threads = [threading.Thread(target=handler.handle, args=(cb(payment),)) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert charges(wallet) == 1
    assert payment.status == "Completed"


def test_failed_callback_fails_payment_and_releases_hold(topup) -> None:
    _, _, wallet, payment, handler = topup
    handler.handle(cb(payment, "failed"))
    assert payment.status == "Failed"
    assert wallet.available == Decimal("500.00")
    assert wallet.held == Decimal("0.00")


def test_success_after_failure_is_ignored_and_flagged_for_support(topup) -> None:
    _, _, wallet, payment, handler = topup
    handler.handle(cb(payment, "failed"))
    late = handler.handle(cb(payment, "success"))
    assert late.ignored and late.flagged_for_support
    assert payment.status == "Failed"
    assert wallet.available == Decimal("500.00")  # money was not moved twice


def test_callback_for_unknown_payment_is_404(env) -> None:
    engine, _, _, _ = env
    app = FastAPI()
    app.include_router(build_callbacks_router(CallbackHandler(engine, {}.get)))
    body = {"reference": "x", "result": "success"}
    response = TestClient(app).post("/callbacks/topupnet", json=body)
    assert response.status_code == 404


def test_callback_endpoint_applies_and_ignores_duplicates(topup) -> None:
    _, _, _, payment, handler = topup
    app = FastAPI()
    app.include_router(build_callbacks_router(handler))
    client = TestClient(app)
    body = {"reference": payment.id, "result": "success"}
    assert client.post("/callbacks/topupnet", json=body).json()["ignored"] is False
    assert client.post("/callbacks/topupnet", json=body).json()["ignored"] is True
    assert payment.status == "Completed"


def test_invalid_result_is_rejected(topup) -> None:
    _, _, _, payment, handler = topup
    with pytest.raises(ValueError):
        handler.handle(TopUpNetCallback(reference=payment.id, result="maybe"))
