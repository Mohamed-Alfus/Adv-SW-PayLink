from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Protocol


class RejectReason(StrEnum):
    ACCOUNT_BLOCKED = "ACCOUNT_BLOCKED"
    SINGLE_PAYMENT_LIMIT = "SINGLE_PAYMENT_LIMIT"
    DAILY_LIMIT = "DAILY_LIMIT"
    VELOCITY = "VELOCITY"


@dataclass(frozen=True)
class PaymentContext:
    """Everything a rule needs to know about the payment being checked."""

    amount: Decimal
    level: str  # "BASIC" or "VERIFIED"
    blocked_until: datetime | None
    paid_today: Decimal  # completed + held payments today, amount only (no fee)
    recent_payment_times: list[datetime]
    now: datetime


@dataclass(frozen=True)
class FraudResult:
    allowed: bool
    reason: RejectReason | None = None
    block_until: datetime | None = None


class FraudRule(Protocol):
    def check(self, ctx: PaymentContext) -> RejectReason | None:
        """Return a reason to reject the payment, or None to pass it on."""


class AccountBlockedRule:
    def check(self, ctx: PaymentContext) -> RejectReason | None:
        if ctx.blocked_until is not None and ctx.blocked_until > ctx.now:
            return RejectReason.ACCOUNT_BLOCKED
        return None


class SingleAmountRule:
    def __init__(self, minimum: Decimal, maximum: Decimal) -> None:
        self._minimum = minimum
        self._maximum = maximum

    def check(self, ctx: PaymentContext) -> RejectReason | None:
        if ctx.amount < self._minimum or ctx.amount > self._maximum:
            return RejectReason.SINGLE_PAYMENT_LIMIT
        return None


class DailyLimitRule:
    def __init__(self, basic: Decimal, verified: Decimal) -> None:
        self._basic = basic
        self._verified = verified

    def check(self, ctx: PaymentContext) -> RejectReason | None:
        limit = self._verified if ctx.level == "VERIFIED" else self._basic
        if ctx.paid_today + ctx.amount > limit:
            return RejectReason.DAILY_LIMIT
        return None


class VelocityRule:
    """More than max_payments in the window: reject and block the account."""

    def __init__(self, max_payments: int, window_seconds: int, block_minutes: int) -> None:
        self._max_payments = max_payments
        self._window = timedelta(seconds=window_seconds)
        self.block_duration = timedelta(minutes=block_minutes)

    def check(self, ctx: PaymentContext) -> RejectReason | None:
        recent = [t for t in ctx.recent_payment_times if ctx.now - t <= self._window]
        if len(recent) >= self._max_payments:
            return RejectReason.VELOCITY
        return None


class FraudChain:
    """Chain of Responsibility: rules run in order and the first rejection wins."""

    def __init__(self, rules: list[FraudRule]) -> None:
        self._rules = rules

    def check(self, ctx: PaymentContext) -> FraudResult:
        for rule in self._rules:
            reason = rule.check(ctx)
            if reason is not None:
                duration = getattr(rule, "block_duration", None)
                block_until = ctx.now + duration if duration else None
                return FraudResult(allowed=False, reason=reason, block_until=block_until)
        return FraudResult(allowed=True)
