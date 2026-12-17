"""Public contract of the Biller Integration module.

The Payment Processing module only depends on this file. Each biller hides its own
protocol behind the BillerAdapter interface (Adapter pattern).
All money crosses this boundary as Decimal in EGP.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Protocol


class BillerResultStatus(StrEnum):
    CONFIRMED = "confirmed"  # biller says paid -> payment Completed
    REFUSED = "refused"  # biller refuses -> payment Failed
    ACCEPTED_PENDING = "accepted_pending"  # TopUpNet "accepted", callback comes later
    NOT_FOUND = "not_found"  # biller has no record of this reference


@dataclass(frozen=True)
class BillInquiry:
    amount: Decimal


@dataclass(frozen=True)
class BillerResult:
    status: BillerResultStatus
    biller_reference: str | None = None
    error_code: str | None = None
    message: str | None = None


class BillerError(Exception):
    """Base class of all errors raised by adapters."""


class BillerInquiryError(BillerError):
    """The inquiry failed (unknown meter, missing field, biller error)."""


class BillerTimeout(BillerError):
    """No answer within the timeout. Payment Processing moves the payment to Unknown."""


class BillerUnavailable(BillerError):
    """Biller is down or unreachable. Treated like a timeout: payment becomes Unknown."""


class BillerAdapter(Protocol):
    def inquire(self, fields: dict[str, str]) -> BillInquiry: ...

    def pay(self, reference: str, amount: Decimal, fields: dict[str, str]) -> BillerResult: ...

    def query_status(self, reference: str) -> BillerResult: ...
