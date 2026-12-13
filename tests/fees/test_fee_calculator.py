from datetime import date
from decimal import Decimal

import pytest

from app.fees.calculator import FeeCalculator, FeePolicy, Promotion
from app.fees.strategies import FixedFee, PercentageFee, TieredFee

DAY = date(2026, 12, 14)


def make_calculator(promotions=None) -> FeeCalculator:
    policies = {
        "ElectroCo": FeePolicy(FixedFee(Decimal("2.50"))),
        "AquaCo": FeePolicy(FixedFee(Decimal("2.50"))),
        "TopUpNet": FeePolicy(PercentageFee(Decimal("0.015"), Decimal("1.00"))),
        "NetCo": FeePolicy(
            TieredFee(Decimal("200.00"), Decimal("2.00"), Decimal("4.00"))
        ),
    }
    return FeeCalculator(
        policies=policies,
        promotions=promotions or [],
        agent_commission_rate=Decimal("0.40"),
    )


def fee_of(calc, biller, amount, day=DAY):
    return calc.quote(biller, Decimal(amount), today=day).fee


def test_electricity_fee_is_fixed_and_total_is_amount_plus_fee():
    quote = make_calculator().quote("ElectroCo", Decimal("350.00"), today=DAY)
    assert quote.amount == Decimal("350.00")
    assert quote.fee == Decimal("2.50")
    assert quote.total == Decimal("352.50")


def test_mobile_topup_fee_is_percentage_with_minimum():
    calc = make_calculator()
    assert fee_of(calc, "TopUpNet", "100.00") == Decimal("1.50")
    assert fee_of(calc, "TopUpNet", "20.00") == Decimal("1.00")


def test_internet_fee_is_tiered():
    calc = make_calculator()
    assert fee_of(calc, "NetCo", "200.00") == Decimal("2.00")
    assert fee_of(calc, "NetCo", "200.01") == Decimal("4.00")


def test_unknown_biller_is_refused():
    with pytest.raises(KeyError):
        make_calculator().quote("Nobody", Decimal("10.00"), today=DAY)


def test_promotion_makes_the_fee_zero_only_for_that_biller_and_dates():
    promo = Promotion("ElectroCo", date(2026, 12, 20), date(2026, 12, 25))
    calc = make_calculator([promo])
    inside = calc.quote("ElectroCo", Decimal("350.00"), today=date(2026, 12, 20))
    assert inside.fee == Decimal("0.00")
    assert inside.total == Decimal("350.00")
    assert fee_of(calc, "ElectroCo", "350.00", date(2026, 12, 25)) == Decimal("0.00")
    assert fee_of(calc, "ElectroCo", "350.00", date(2026, 12, 19)) == Decimal("2.50")
    assert fee_of(calc, "ElectroCo", "350.00", date(2026, 12, 26)) == Decimal("2.50")
    assert fee_of(calc, "AquaCo", "350.00", date(2026, 12, 22)) == Decimal("2.50")


def test_agent_commission_is_forty_percent_of_the_fee():
    quote = make_calculator().quote(
        "ElectroCo", Decimal("350.00"), today=DAY, by_agent=True
    )
    assert quote.agent_commission == Decimal("1.00")


def test_no_commission_when_not_paid_by_an_agent():
    quote = make_calculator().quote("ElectroCo", Decimal("350.00"), today=DAY)
    assert quote.agent_commission == Decimal("0.00")


def test_commission_is_zero_when_the_fee_is_zero_because_of_a_promotion():
    promo = Promotion("ElectroCo", date(2026, 12, 20), date(2026, 12, 25))
    quote = make_calculator([promo]).quote(
        "ElectroCo", Decimal("350.00"), today=date(2026, 12, 21), by_agent=True
    )
    assert quote.agent_commission == Decimal("0.00")


def test_commission_is_rounded_to_two_decimals():
    # fee = 1.5% of 67.50 = 1.0125 -> 1.01 ; commission = 40% of 1.01 = 0.404 -> 0.40
    quote = make_calculator().quote(
        "TopUpNet", Decimal("67.50"), today=DAY, by_agent=True
    )
    assert quote.fee == Decimal("1.01")
    assert quote.agent_commission == Decimal("0.40")


def test_float_amount_is_rejected():
    with pytest.raises(TypeError):
        make_calculator().quote("ElectroCo", 350.0, today=DAY)