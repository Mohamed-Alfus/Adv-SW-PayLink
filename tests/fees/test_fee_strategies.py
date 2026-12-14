from decimal import Decimal

import pytest

from app.fees.strategies import FixedFee, PercentageFee, TieredFee


def test_fixed_fee_does_not_depend_on_amount():
    strategy = FixedFee(Decimal("2.50"))
    assert strategy.calculate(Decimal("350.00")) == Decimal("2.50")
    assert strategy.calculate(Decimal("5.00")) == Decimal("2.50")


def test_percentage_fee_is_one_and_a_half_percent():
    strategy = PercentageFee(rate=Decimal("0.015"), minimum=Decimal("1.00"))
    assert strategy.calculate(Decimal("100.00")) == Decimal("1.50")


def test_percentage_fee_never_goes_below_the_minimum():
    # 1.5% of 20.00 is 0.30, so the minimum of 1.00 applies
    strategy = PercentageFee(rate=Decimal("0.015"), minimum=Decimal("1.00"))
    assert strategy.calculate(Decimal("20.00")) == Decimal("1.00")


def test_percentage_fee_is_rounded_half_up_to_two_decimals():
    strategy = PercentageFee(rate=Decimal("0.015"), minimum=Decimal("1.00"))
    # 1.5% of 123.45 = 1.85175 -> 1.85
    assert strategy.calculate(Decimal("123.45")) == Decimal("1.85")
    # 1.5% of 100.50 = 1.5075 -> 1.51
    assert strategy.calculate(Decimal("100.50")) == Decimal("1.51")


def test_tiered_fee_uses_low_fee_up_to_the_threshold():
    strategy = TieredFee(
        threshold=Decimal("200.00"),
        low_fee=Decimal("2.00"),
        high_fee=Decimal("4.00"),
    )
    assert strategy.calculate(Decimal("50.00")) == Decimal("2.00")
    assert strategy.calculate(Decimal("200.00")) == Decimal("2.00")


def test_tiered_fee_uses_high_fee_above_the_threshold():
    strategy = TieredFee(
        threshold=Decimal("200.00"),
        low_fee=Decimal("2.00"),
        high_fee=Decimal("4.00"),
    )
    assert strategy.calculate(Decimal("200.01")) == Decimal("4.00")


def test_float_amounts_are_rejected():
    strategy = PercentageFee(rate=Decimal("0.015"), minimum=Decimal("1.00"))
    with pytest.raises(TypeError):
        strategy.calculate(100.0)