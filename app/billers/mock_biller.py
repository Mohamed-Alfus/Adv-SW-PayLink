import uuid
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class BillerStatus(StrEnum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"
    PENDING = "PENDING"
   


BILLER_TIMEOUT_SECONDS = 12


@dataclass
class BillerResponse:
    transaction_id: str
    status: BillerStatus
    message: str


class MockBiller:
    def __init__(self, timeout_seconds=BILLER_TIMEOUT_SECONDS):
        self.transactions = {}
        self.timeout_seconds = timeout_seconds

    def pay(
        self,
        payment_id: str,
        service_id: str,
        amount: Decimal,
    ) -> BillerResponse:
        if payment_id in self.transactions:
            return self.transactions[payment_id]

        if amount <= Decimal("0"):
            response = BillerResponse(
                transaction_id="",
                status=BillerStatus.FAILED,
                message="Invalid payment amount",
            )
        else:
            response = BillerResponse(
                transaction_id=str(uuid.uuid4()),
                status=BillerStatus.COMPLETED,
                message=f"{service_id} payment successful",
            )

        self.transactions[payment_id] = response
        return response

    def check_status(self, payment_id: str):
        return self.transactions.get(payment_id)
