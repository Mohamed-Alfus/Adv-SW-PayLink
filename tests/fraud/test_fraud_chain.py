from datetime import datetime, timedelta
from decimal import Decimal

from app.fraud.chain import (
    AccountBlockedRule,
    DailyLimitRule,
    FraudChain,
    PaymentContext,
    RejectReason,
    SingleAmountRule,
    VelocityRule,
)

NOW = datetime(2026, 12, 14, 12, 0, 0)


def make_chain() -> FraudChain:
    return FraudChain(
        [
            AccountBlockedRule(),
            SingleAmountRule(minimum=Decimal("5.00"), maximum=Decimal("10000.00")),
            DailyLimitRule(basic=Decimal("5000.00"), verified=Decimal("30000.00")),
            VelocityRule(max_payments=5, window_seconds=60, block_minutes=10),
        ]
    )


def make_context(**overrides) -> PaymentContext:
    values = {
        "amount": Decimal("100.00"),
        "level": "BASIC",
        "blocked_until": None,
        "paid_today": Decimal("0.00"),
        "recent_payment_times": [],
        "now": NOW,
    }
    values.update(overrides)
    return PaymentContext(**values)


def test_a_normal_payment_passes_every_rule():
    result = make_chain().check(make_context())
    assert result.allowed is True
    assert result.reason is None


def test_blocked_account_is_rejected():
    ctx = make_context(blocked_until=NOW + timedelta(minutes=3))
    result = make_chain().check(ctx)
    assert result.allowed is False
    assert result.reason == RejectReason.ACCOUNT_BLOCKED


def test_block_that_has_expired_no_longer_applies():
    ctx = make_context(blocked_until=NOW - timedelta(seconds=1))
    assert make_chain().check(ctx).allowed is True


def test_amount_below_minimum_or_above_maximum_is_rejected():
    chain = make_chain()
    for amount in ("4.99", "10000.01"):
        result = chain.check(make_context(amount=Decimal(amount)))
        assert result.reason == RejectReason.SINGLE_PAYMENT_LIMIT


def test_amount_exactly_at_the_limits_is_allowed():
    chain = make_chain()
    assert chain.check(make_context(amount=Decimal("5.00"))).allowed is True
    verified = make_context(amount=Decimal("10000.00"), level="VERIFIED")
    assert chain.check(verified).allowed is True


def test_basic_daily_limit_counts_what_was_already_paid_today():
    ctx = make_context(amount=Decimal("200.00"), paid_today=Decimal("4900.00"))
    result = make_chain().check(ctx)
    assert result.reason == RejectReason.DAILY_LIMIT


def test_basic_account_can_reach_the_daily_limit_exactly():
    ctx = make_context(amount=Decimal("100.00"), paid_today=Decimal("4900.00"))
    assert make_chain().check(ctx).allowed is True


def test_verified_account_has_a_higher_daily_limit():
    ctx = make_context(
        amount=Decimal("1000.00"), level="VERIFIED", paid_today=Decimal("6000.00")
    )
    assert make_chain().check(ctx).allowed is True


def test_sixth_payment_in_sixty_seconds_is_rejected_and_blocks_for_ten_minutes():
    times = [NOW - timedelta(seconds=s) for s in (50, 40, 30, 20, 10)]
    chain = make_chain()
    result = chain.check(make_context(recent_payment_times=times))
    assert result.allowed is False
    assert result.reason == RejectReason.VELOCITY
    assert result.block_until == NOW + timedelta(minutes=10)


def test_five_payments_in_sixty_seconds_are_still_allowed():
    times = [NOW - timedelta(seconds=s) for s in (50, 40, 30, 20)]
    assert make_chain().check(make_context(recent_payment_times=times)).allowed is True


def test_payments_older_than_sixty_seconds_are_not_counted():
    times = [NOW - timedelta(seconds=s) for s in (61, 90, 120, 150, 180, 200)]
    assert make_chain().check(make_context(recent_payment_times=times)).allowed is True


def test_chain_stops_at_the_first_rule_that_rejects():
    ctx = make_context(
        amount=Decimal("20000.00"), blocked_until=NOW + timedelta(minutes=1)
    )
    result = make_chain().check(ctx)
    assert result.reason == RejectReason.ACCOUNT_BLOCKED


def test_a_new_rule_can_be_added_without_changing_the_others():
    class NoRoundAmounts:
        def check(self, ctx):
            if ctx.amount % Decimal("100") == 0:
                return RejectReason.SINGLE_PAYMENT_LIMIT
            return None

    chain = FraudChain([NoRoundAmounts()])
    assert chain.check(make_context(amount=Decimal("200.00"))).allowed is False
    assert chain.check(make_context(amount=Decimal("201.00"))).allowed is True
