from decimal import Decimal

import pytest

from app.billers.aquaco.adapter import AquaCoAdapter
from app.billers.base import BillerInquiryError, BillerResultStatus, BillerUnavailable

BILL = {"bill_number": "WATER-1001"}  # the mock says this bill is 80.00


@pytest.fixture()
def adapter(aquaco_client) -> AquaCoAdapter:
    return AquaCoAdapter(client=aquaco_client)


def test_inquiry_returns_bill_amount(adapter) -> None:
    assert adapter.inquire(BILL).amount == Decimal("80.00")


def test_inquiry_unknown_bill_raises(adapter) -> None:
    with pytest.raises(BillerInquiryError):
        adapter.inquire({"bill_number": "NOPE"})


def test_pay_is_confirmed(adapter) -> None:
    result = adapter.pay("PAY-A1", Decimal("80.00"), BILL)
    assert result.status == BillerResultStatus.CONFIRMED
    assert result.biller_reference.startswith("AQ-")


def test_pay_above_bill_amount_is_refused(adapter) -> None:
    result = adapter.pay("PAY-A2", Decimal("100.00"), BILL)
    assert result.status == BillerResultStatus.REFUSED
    assert result.error_code == "AMOUNT_EXCEEDS_BILL"


def test_pay_refused_when_bill_closed(adapter, aquaco_client) -> None:
    aquaco_client.post("/admin/behavior", json={"mode": "refuse"})
    result = adapter.pay("PAY-A3", Decimal("80.00"), BILL)
    assert result.status == BillerResultStatus.REFUSED
    assert result.error_code == "BILL_CLOSED"


def test_same_reference_twice_is_recorded_once(adapter, aquaco_client) -> None:
    adapter.pay("PAY-A4", Decimal("80.00"), BILL)
    adapter.pay("PAY-A4", Decimal("80.00"), BILL)
    assert aquaco_client.get("/admin/stats").json()["payments_received"] == 1


def test_biller_down_raises_unavailable(adapter, aquaco_client) -> None:
    aquaco_client.post("/admin/behavior", json={"mode": "down"})
    with pytest.raises(BillerUnavailable):
        adapter.pay("PAY-A5", Decimal("80.00"), BILL)


def test_query_status(adapter) -> None:
    assert adapter.query_status("PAY-A6").status == BillerResultStatus.NOT_FOUND
    adapter.pay("PAY-A6", Decimal("80.00"), BILL)
    assert adapter.query_status("PAY-A6").status == BillerResultStatus.CONFIRMED
