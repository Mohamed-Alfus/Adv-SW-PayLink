import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum

ZERO = Decimal("0.00")


class EntryType(StrEnum):
    TOPUP = "TOPUP"
    HOLD = "HOLD"
    RELEASE = "RELEASE"
    CHARGE = "CHARGE"


class InsufficientFunds(Exception):
    """Raised when a wallet does not have enough available or held money."""


@dataclass(frozen=True)
class LedgerEntry:
    """One immutable money movement. Corrections are new entries, never edits."""

    entry_type: EntryType
    amount: Decimal
    available_delta: Decimal
    held_delta: Decimal
    reference: str
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def _check_amount(amount: object) -> Decimal:
    if not isinstance(amount, Decimal):
        raise TypeError("amount must be a Decimal, not float or int")
    if amount <= ZERO:
        raise ValueError("amount must be greater than zero")
    return amount


class Wallet:
    """A wallet whose balances are always computed from its ledger entries."""

    def __init__(self, wallet_id: str) -> None:
        self.wallet_id = wallet_id
        self._entries: list[LedgerEntry] = []
        self._lock = threading.RLock()

    @property
    def entries(self) -> tuple[LedgerEntry, ...]:
        return tuple(self._entries)

    @property
    def available(self) -> Decimal:
        return sum((e.available_delta for e in self._entries), ZERO)

    @property
    def held(self) -> Decimal:
        return sum((e.held_delta for e in self._entries), ZERO)

    def top_up(self, amount: Decimal, reference: str) -> LedgerEntry:
        amount = _check_amount(amount)
        return self._add(EntryType.TOPUP, amount, amount, ZERO, reference)

    def hold(self, amount: Decimal, payment_id: str) -> LedgerEntry:
        amount = _check_amount(amount)
        with self._lock:
            if amount > self.available:
                raise InsufficientFunds("not enough available balance")
            return self._add(EntryType.HOLD, amount, -amount, amount, payment_id)

    def release(self, amount: Decimal, payment_id: str) -> LedgerEntry:
        amount = _check_amount(amount)
        with self._lock:
            if amount > self.held:
                raise InsufficientFunds("not enough held balance")
            return self._add(EntryType.RELEASE, amount, amount, -amount, payment_id)

    def charge(self, amount: Decimal, payment_id: str) -> LedgerEntry:
        amount = _check_amount(amount)
        with self._lock:
            if amount > self.held:
                raise InsufficientFunds("not enough held balance")
            return self._add(EntryType.CHARGE, amount, ZERO, -amount, payment_id)

    def _add(
        self,
        entry_type: EntryType,
        amount: Decimal,
        available_delta: Decimal,
        held_delta: Decimal,
        reference: str,
    ) -> LedgerEntry:
        entry = LedgerEntry(entry_type, amount, available_delta, held_delta, reference)
        self._entries.append(entry)
        return entry
