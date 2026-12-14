from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.fees.strategies import FeeStrategy

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class FeePolicy:
    """The fee rule of one biller (a strategy chosen from configuration)."""

    strategy: FeeStrategy


@dataclass(frozen=True)
class Promotion:
    """During the promotion the fee of one biller is zero. Both dates are included."""

    biller: str
    start: date
    end: date

    def covers(self, biller: str, today: date) -> bool:
        return self.biller == biller and self.start <= today <= self.end


@dataclass(frozen=True)
class Quote:
    amount: Decimal
    fee: Decimal
    total: Decimal
    agent_commission: Decimal


class FeeCalculator:
    def __init__(
        self,
        policies: dict[str, FeePolicy],
        promotions: list[Promotion],
        agent_commission_rate: Decimal,
    ) -> None:
        self._policies = policies
        self._promotions = promotions
        self._commission_rate = agent_commission_rate

    def quote(
        self,
        biller: str,
        amount: Decimal,
        today: date,
        by_agent: bool = False,
    ) -> Quote:
        if not isinstance(amount, Decimal):
            raise TypeError("amount must be a Decimal, not float or int")
        policy = self._policies[biller]  # KeyError for an unknown biller

        if any(p.covers(biller, today) for p in self._promotions):
            fee = ZERO
        else:
            fee = policy.strategy.calculate(amount)

        commission = ZERO
        if by_agent:
            commission = (fee * self._commission_rate).quantize(
                TWO_PLACES, rounding=ROUND_HALF_UP
            )
        return Quote(
            amount=amount,
            fee=fee,
            total=amount + fee,
            agent_commission=commission,
        )