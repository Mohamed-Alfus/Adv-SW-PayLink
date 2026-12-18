from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum


class DifferenceType(StrEnum):
    MISSING_IN_PAYLINK = "MISSING_IN_PAYLINK"
    FAILED_BUT_SETTLED = "FAILED_BUT_SETTLED"
    UNKNOWN_NOT_SETTLED = "UNKNOWN_NOT_SETTLED"


@dataclass(frozen=True)
class SettlementRecord:
    biller_reference: str
    amount: Decimal
    biller_status: str


@dataclass(frozen=True)
class SettlementFile:
    biller: str
    business_date: date
    file_name: str
    records: tuple[SettlementRecord, ...] = field(default_factory=tuple)


@dataclass
class ReconciliationItem:
    payment_id: str | None
    difference: DifferenceType
    flagged_for_support: bool = True
    note: str = ""


@dataclass
class ReconciliationReport:
    biller: str
    business_date: date
    generated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    items: list[ReconciliationItem] = field(default_factory=list)
    matched: int = 0