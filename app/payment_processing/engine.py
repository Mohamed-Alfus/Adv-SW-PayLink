from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from app.billers.mock_biller import BillerStatus, MockBiller
from app.payment_processing.states import (
    Completed,
    Failed,
    FundsHeld,
    Rejected,
    SentToBiller,
    Unknown,
)
from app.wallet.ledger import InsufficientFunds

BILLER_TIMEOUT_SECONDS = 12

# Shared executor for biller calls.
_BILLER_EXECUTOR = ThreadPoolExecutor(max_workers=10)


class PaymentEngine:
    def __init__(
        self,
        accounts,
        audit,
        biller=None,
        timeout_seconds=BILLER_TIMEOUT_SECONDS,
    ):
        if timeout_seconds <= 0:
            raise ValueError("Timeout must be positive")

        self.accounts = accounts
        self.audit = audit
        self.biller = biller or MockBiller()
        self.timeout_seconds = timeout_seconds

    def _transition(self, payment, new_state):
        if not payment.state.can_transition_to(new_state):
            raise ValueError(f"Invalid transition: {payment.status} -> {new_state.name}")

        old_status = payment.status

        payment.state = new_state
        payment.updated_at = datetime.now(UTC)

        self.audit.record(
            actor_id=payment.customer_id,
            action="PAYMENT_STATE_CHANGED",
            entity_type="PAYMENT",
            entity_id=payment.id,
            reason="Payment state transition",
            old_value={"status": old_status},
            new_value={"status": payment.status},
        )

    def start_payment(self, payment, fraud_passed=True):
        if payment.status != "Initiated":
            raise ValueError("Payment has already been started")

        if self.accounts.is_blocked(payment.customer_id):
            raise ValueError("Customer account is blocked")

        wallet = self.accounts.wallet_of(payment.customer_id)

        if not fraud_passed:
            payment.failure_reason = "Fraud check failed"
            self._transition(payment, Rejected())
            return payment

        try:
            wallet.hold(payment.total, payment.id)

        except InsufficientFunds:
            payment.failure_reason = "Insufficient funds"
            self._transition(payment, Rejected())
            return payment

        self._transition(payment, FundsHeld())

        self.audit.record(
            actor_id=payment.customer_id,
            action="PAYMENT_FUNDS_HELD",
            entity_type="PAYMENT",
            entity_id=payment.id,
            reason="Funds reserved for payment",
            amount=payment.total,
        )

        return payment

    def send_to_biller(self, payment):
        self._transition(payment, SentToBiller())
        return payment

    def complete_payment(self, payment):
        if payment.status not in ("SentToBiller", "Unknown"):
            if payment.status == "Completed":
                return payment
            raise ValueError("Payment cannot be completed")

        wallet = self.accounts.wallet_of(payment.customer_id)
        wallet.charge(payment.total, payment.id)

        self._transition(payment, Completed())

        self.audit.record(
            actor_id=payment.customer_id,
            action="PAYMENT_CHARGED",
            entity_type="PAYMENT",
            entity_id=payment.id,
            reason="Biller confirmed payment",
            amount=payment.total,
        )

        payment.next_retry_at = None
        return payment

    def mark_unknown(self, payment):
        self._transition(payment, Unknown())

        payment.next_retry_at = datetime.now(UTC) + timedelta(minutes=1)

        return payment

    def fail_payment(self, payment, reason):
        if payment.status not in ("SentToBiller", "Unknown"):
            if payment.status == "Failed":
                return payment
            raise ValueError("Payment cannot be failed")

        wallet = self.accounts.wallet_of(payment.customer_id)
        wallet.release(payment.total, payment.id)

        payment.failure_reason = reason

        self._transition(payment, Failed())

        self.audit.record(
            actor_id=payment.customer_id,
            action="PAYMENT_FUNDS_RELEASED",
            entity_type="PAYMENT",
            entity_id=payment.id,
            reason=reason,
            amount=payment.total,
        )

        payment.next_retry_at = None
        return payment

    def recover_unknown(self, payment, biller_result):
        if payment.status != "Unknown":
            raise ValueError("Payment is not Unknown")

        if biller_result is True:
            return self.complete_payment(payment)

        if biller_result is False:
            return self.fail_payment(
                payment,
                "Biller confirmed payment was not received",
            )

        # Uncertain result: funds remain held.
        return payment

    def process_with_biller(self, payment, fraud_passed=True):
        # Step 1: Reserve customer funds.
        self.start_payment(payment, fraud_passed)

        if payment.status == "Rejected":
            return payment

        # Step 2: Send payment to biller.
        self.send_to_biller(payment)

        # Step 3: Call biller with a real deadline.
        # The biller is paid the bill amount only; the fee is PayLink's own income.
        biller_args = {
            "payment_id": payment.id,
            "service_id": payment.service_id,
            "amount": payment.amount,
        }
        if payment.request_fields:
            biller_args["fields"] = payment.request_fields

        future = _BILLER_EXECUTOR.submit(self.biller.pay, **biller_args)

        try:
            response = future.result(timeout=self.timeout_seconds)

        except (TimeoutError, ConnectionError):
            # Do not release funds: biller result is uncertain.
            self.mark_unknown(payment)
            return payment

        # Step 4: Process biller response.
        if response.status == BillerStatus.COMPLETED:
            payment.biller_transaction_id = response.transaction_id
            return self.complete_payment(payment)

        if response.status == BillerStatus.FAILED:
            return self.fail_payment(payment, response.message)

        if response.status == BillerStatus.UNKNOWN:
            self.mark_unknown(payment)
            return payment

        if response.status == BillerStatus.PENDING:
            # Asynchronous biller (TopUpNet): stay SentToBiller until the callback arrives.
            payment.biller_transaction_id = response.transaction_id
            return payment

        raise ValueError("Unexpected biller response")
