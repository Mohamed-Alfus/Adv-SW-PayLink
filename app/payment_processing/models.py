import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from app.payment_processing.states import Initiated, PaymentState


@dataclass
class Payment:
    customer_id: str
    service_id: str
    amount: Decimal
    fee: Decimal
    agent_id: str | None = None
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    reference: str = field(
        default_factory=lambda: f"PAY-{uuid.uuid4().hex[:12].upper()}"
    )
    state: PaymentState = field(default_factory=Initiated)
    failure_reason: str | None = None
    retry_count: int = 0
    next_retry_at: datetime | None = None
    request_fields: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self):
        if not isinstance(self.amount, Decimal):
            raise TypeError("amount must be Decimal")

        if not isinstance(self.fee, Decimal):
            raise TypeError("fee must be Decimal")

        if not self.amount.is_finite() or not self.fee.is_finite():
            raise ValueError("amount and fee must be finite")

        if self.amount <= Decimal("0.00"):
            raise ValueError("amount must be greater than zero")

        if self.fee < Decimal("0.00"):
            raise ValueError("fee cannot be negative")

    @property
    def total(self):
        return self.amount + self.fee

    @property
    def status(self):
        return self.state.name