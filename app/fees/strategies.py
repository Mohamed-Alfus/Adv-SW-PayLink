from abc import ABC, abstractmethod
from decimal import ROUND_HALF_UP, Decimal

TWO_PLACES = Decimal("0.01")


def _require_decimal(amount: object) -> Decimal:
    """Money is always Decimal. Floats are refused on purpose."""
    if not isinstance(amount, Decimal):
        raise TypeError("amount must be a Decimal, not float or int")
    return amount


def _round_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class FeeStrategy(ABC):
    """One way of calculating the service fee for a payment amount."""

    @abstractmethod
    def calculate(self, amount: Decimal) -> Decimal:
        raise NotImplementedError


class FixedFee(FeeStrategy):
    def __init__(self, fee: Decimal) -> None:
        self._fee = fee

    def calculate(self, amount: Decimal) -> Decimal:
        _require_decimal(amount)
        return self._fee


class PercentageFee(FeeStrategy):
    def __init__(self, rate: Decimal, minimum: Decimal) -> None:
        self._rate = rate
        self._minimum = minimum

    def calculate(self, amount: Decimal) -> Decimal:
        amount = _require_decimal(amount)
        fee = _round_money(amount * self._rate)
        return max(fee, self._minimum)


class TieredFee(FeeStrategy):
    def __init__(self, threshold: Decimal, low_fee: Decimal, high_fee: Decimal) -> None:
        self._threshold = threshold
        self._low_fee = low_fee
        self._high_fee = high_fee

    def calculate(self, amount: Decimal) -> Decimal:
        amount = _require_decimal(amount)
        return self._low_fee if amount <= self._threshold else self._high_fee
