
from datetime import UTC, datetime, timedelta

RETRY_DELAYS = [1, 5, 15]
MAX_RETRIES = len(RETRY_DELAYS)


class RetryCommand:
    def __init__(self, payment, status_checker, engine):
        self.payment = payment
        self.status_checker = status_checker
        self.engine = engine

    def execute(self):
        if self.payment.status != "Unknown":
            raise ValueError("Only Unknown payments can be retried")

        if self.payment.retry_count >= MAX_RETRIES:
            return "RECONCILIATION_REQUIRED"

        now = datetime.now(UTC)

        if (
                self.payment.next_retry_at is not None
                and now < self.payment.next_retry_at
        ):
            return "NOT_DUE"

        result = self.status_checker(self.payment)

        if result == "COMPLETED":
            self.engine.recover_unknown(self.payment, True)
            self.payment.next_retry_at = None
            return "COMPLETED"

        if result == "FAILED":
            self.engine.recover_unknown(self.payment, False)
            self.payment.next_retry_at = None
            return "FAILED"

        if result != "UNKNOWN":
            raise ValueError("Invalid biller status")

        self.payment.retry_count += 1

        if self.payment.retry_count >= MAX_RETRIES:
            self.payment.next_retry_at = None
            return "RECONCILIATION_REQUIRED"

        delay = RETRY_DELAYS[self.payment.retry_count - 1]
        self.payment.next_retry_at = now + timedelta(minutes=delay)

        return "UNKNOWN"
