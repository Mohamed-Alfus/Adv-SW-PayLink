import time
from decimal import Decimal

import pytest

from app.accounts.service import AccountService, Role
from app.audit.log import AuditLog
from app.billers.mock_biller import (
    BillerResponse,
    BillerStatus,
    MockBiller,
)
from app.payment_processing.engine import PaymentEngine
from app.payment_processing.models import Payment


class FakeBiller:
    def __init__(self, status):
        self.status = status

    def pay(self, payment_id, service_id, amount):
        if self.status == "TIMEOUT":
            raise TimeoutError("Biller timed out")

        return BillerResponse(
            transaction_id="TEST-TRANSACTION",
            status=self.status,
            message="Test biller response",
        )


@pytest.fixture
def setup():
    audit = AuditLog()
    accounts = AccountService(audit)

    customer = accounts.register(
        name="Test Customer",
        phone="01000000001",
        email="test@example.com",
        password="Test123456",
        role=Role.CUSTOMER,
    )

    wallet = accounts.wallet_of(customer.id)
    wallet.top_up(Decimal("500.00"), "TEST-TOPUP")

    payment = Payment(
        customer_id=customer.id,
        service_id="TEST-SERVICE",
        amount=Decimal("100.00"),
        fee=Decimal("5.00"),
    )

    return audit, accounts, wallet, customer, payment


def test_successful_payment(setup):
    audit, accounts, wallet, customer, payment = setup

    engine = PaymentEngine(accounts, audit, MockBiller())

    engine.process_with_biller(payment)

    assert payment.status == "Completed"
    assert payment.biller_transaction_id is not None
    assert wallet.available == Decimal("395.00")
    assert wallet.held == Decimal("0.00")


def test_insufficient_funds():
    audit = AuditLog()
    accounts = AccountService(audit)

    customer = accounts.register(
        name="Poor Customer",
        phone="01000000002",
        email="poor@example.com",
        password="Test123456",
        role=Role.CUSTOMER,
    )

    wallet = accounts.wallet_of(customer.id)

    payment = Payment(
        customer_id=customer.id,
        service_id="TEST-SERVICE",
        amount=Decimal("100.00"),
        fee=Decimal("5.00"),
    )

    engine = PaymentEngine(accounts, audit)

    engine.process_with_biller(payment)

    assert payment.status == "Rejected"
    assert payment.failure_reason == "Insufficient funds"
    assert wallet.available == Decimal("0.00")
    assert wallet.held == Decimal("0.00")

def test_fraud_rejection(setup):
    audit, accounts, wallet, customer, payment = setup

    engine = PaymentEngine(accounts, audit)

    engine.process_with_biller(payment, fraud_passed=False)

    assert payment.status == "Rejected"
    assert payment.failure_reason == "Fraud check failed"
    assert wallet.available == Decimal("500.00")
    assert wallet.held == Decimal("0.00")


def test_failed_biller_payment(setup):
    audit, accounts, wallet, customer, payment = setup

    biller = FakeBiller(BillerStatus.FAILED)
    engine = PaymentEngine(accounts, audit, biller)

    engine.process_with_biller(payment)

    assert payment.status == "Failed"
    assert wallet.available == Decimal("500.00")
    assert wallet.held == Decimal("0.00")


def test_unknown_biller_response(setup):
    audit, accounts, wallet, customer, payment = setup

    biller = FakeBiller(BillerStatus.UNKNOWN)
    engine = PaymentEngine(accounts, audit, biller)

    engine.process_with_biller(payment)

    assert payment.status == "Unknown"
    assert wallet.available == Decimal("395.00")
    assert wallet.held == Decimal("105.00")
    assert payment.next_retry_at is not None


def test_timeout_marks_payment_unknown(setup):
    audit, accounts, wallet, customer, payment = setup

    biller = FakeBiller("TIMEOUT")
    engine = PaymentEngine(accounts, audit, biller)

    engine.process_with_biller(payment)

    assert payment.status == "Unknown"
    assert wallet.held == Decimal("105.00")


def test_unknown_payment_can_be_recovered_as_completed(setup):
    audit, accounts, wallet, customer, payment = setup

    engine = PaymentEngine(accounts, audit)

    engine.start_payment(payment)
    engine.send_to_biller(payment)
    engine.mark_unknown(payment)

    engine.recover_unknown(payment, True)

    assert payment.status == "Completed"
    assert wallet.available == Decimal("395.00")
    assert wallet.held == Decimal("0.00")


def test_unknown_payment_can_be_recovered_as_failed(setup):
    audit, accounts, wallet, customer, payment = setup

    engine = PaymentEngine(accounts, audit)

    engine.start_payment(payment)
    engine.send_to_biller(payment)
    engine.mark_unknown(payment)

    engine.recover_unknown(payment, False)

    assert payment.status == "Failed"
    assert wallet.available == Decimal("500.00")
    assert wallet.held == Decimal("0.00")


def test_unknown_payment_keeps_funds_held(setup):
    audit, accounts, wallet, customer, payment = setup

    engine = PaymentEngine(accounts, audit)

    engine.start_payment(payment)
    engine.send_to_biller(payment)
    engine.mark_unknown(payment)

    engine.recover_unknown(payment, None)

    assert payment.status == "Unknown"
    assert wallet.held == Decimal("105.00")


def test_completed_payment_is_not_charged_twice(setup):
    audit, accounts, wallet, customer, payment = setup

    engine = PaymentEngine(accounts, audit)

    engine.start_payment(payment)
    engine.send_to_biller(payment)
    engine.complete_payment(payment)
    engine.complete_payment(payment)

    assert payment.status == "Completed"
    assert wallet.available == Decimal("395.00")
    assert wallet.held == Decimal("0.00")


def test_payment_transition_is_audited(setup):
    audit, accounts, wallet, customer, payment = setup

    engine = PaymentEngine(accounts, audit)

    engine.process_with_biller(payment)

    actions = [
        record.action for record in audit.records
        if record.entity_id == payment.id
    ]

    assert "PAYMENT_STATE_CHANGED" in actions
    assert "PAYMENT_FUNDS_HELD" in actions
    assert "PAYMENT_CHARGED" in actions

class SlowBiller:
    def pay(self, payment_id, service_id, amount):
        time.sleep(0.1)
        raise TimeoutError("Biller response timed out")


def test_slow_biller_exceeds_timeout(setup):
    audit, accounts, wallet, customer, payment = setup

    engine = PaymentEngine(
        accounts,
        audit,
        SlowBiller(),
        timeout_seconds=0.01,
    )

    engine.process_with_biller(payment)

    assert payment.status == "Unknown"
    assert wallet.available == Decimal("395.00")
    assert wallet.held == Decimal("105.00")
