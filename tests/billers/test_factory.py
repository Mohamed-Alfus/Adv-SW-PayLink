from decimal import Decimal

import pytest

from app.billers.base import BillerResult, BillerResultStatus, BillInquiry
from app.billers.factory import BillerAdapterFactory, UnknownBiller


class FakeAdapter:
    """A brand new biller added without touching any existing module (hard case 8)."""

    def inquire(self, fields: dict[str, str]) -> BillInquiry:
        return BillInquiry(amount=Decimal("10.00"))

    def pay(self, reference: str, amount: Decimal, fields: dict[str, str]) -> BillerResult:
        return BillerResult(status=BillerResultStatus.CONFIRMED, biller_reference="F-1")

    def query_status(self, reference: str) -> BillerResult:
        return BillerResult(status=BillerResultStatus.CONFIRMED, biller_reference="F-1")


def test_factory_returns_registered_adapter() -> None:
    factory = BillerAdapterFactory()
    factory.register("FakeCo", FakeAdapter)
    assert isinstance(factory.for_biller("FakeCo"), FakeAdapter)


def test_factory_unknown_biller_raises() -> None:
    with pytest.raises(UnknownBiller):
        BillerAdapterFactory().for_biller("Nope")


def test_new_biller_works_through_the_same_factory() -> None:
    factory = BillerAdapterFactory()
    factory.register("FakeCo", FakeAdapter)
    result = factory.for_biller("FakeCo").pay("R-1", Decimal("10.00"), {})
    assert result.status == BillerResultStatus.CONFIRMED
