from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from app.billers.base import (
    BillerInquiryError,
    BillerResultStatus,
    BillerTimeout,
    BillerUnavailable,
)
from app.billers.electroco.adapter import ElectroCoAdapter, from_piasters, to_piasters

METER = {"meter_number": "12345678"}


@pytest.fixture()
def adapter(electroco_client: TestClient) -> ElectroCoAdapter:
    return ElectroCoAdapter(client=electroco_client)


def test_inquiry_returns_amount_due_in_egp(adapter) -> None:
    assert adapter.inquire(METER).amount == Decimal("350.00")  # mock sends 35000 piasters


def test_inquiry_unknown_meter_raises(adapter) -> None:
    with pytest.raises(BillerInquiryError):
        adapter.inquire({"meter_number": "00000000"})


def test_inquiry_requires_meter_number(adapter) -> None:
    with pytest.raises(BillerInquiryError):
        adapter.inquire({})


def test_pay_is_confirmed(adapter) -> None:
    result = adapter.pay("PAY-1", Decimal("350.00"), METER)
    assert result.status == BillerResultStatus.CONFIRMED
    assert result.biller_reference is not None


def test_amount_is_sent_in_piasters(adapter, electroco_client) -> None:
    adapter.pay("PAY-P", Decimal("350.50"), METER)
    raw = electroco_client.get("/admin/payments").json()["PAY-P"]
    assert raw["amountPiasters"] == 35050  # an integer number of piasters, not 350.50


def test_piaster_conversion_is_exact() -> None:
    assert to_piasters(Decimal("350.00")) == 35000
    assert to_piasters(Decimal("0.01")) == 1
    assert from_piasters(12050) == Decimal("120.50")
    with pytest.raises(ValueError):
        to_piasters(Decimal("10.005"))


def test_unsigned_request_is_rejected_by_biller(electroco_client) -> None:
    response = electroco_client.post("/v2/inquiry", json={"meterNumber": "12345678"})
    assert response.status_code == 401


def test_wrong_secret_cannot_pay(electroco_client) -> None:
    wrong = ElectroCoAdapter(client=electroco_client, secret="not-the-secret")
    with pytest.raises(BillerUnavailable):
        wrong.pay("PAY-W", Decimal("350.00"), METER)
    assert electroco_client.get("/admin/stats").json()["payments_received"] == 0


def test_pay_refused_returns_error_code(adapter, electroco_client) -> None:
    electroco_client.post("/admin/behavior", json={"mode": "refuse"})
    result = adapter.pay("PAY-2", Decimal("350.00"), METER)
    assert result.status == BillerResultStatus.REFUSED
    assert result.error_code == "E-BILL-CLOSED"


def test_same_reference_twice_is_recorded_once(adapter, electroco_client) -> None:
    first = adapter.pay("PAY-3", Decimal("350.00"), METER)
    second = adapter.pay("PAY-3", Decimal("350.00"), METER)
    assert first.biller_reference == second.biller_reference
    assert electroco_client.get("/admin/stats").json()["payments_received"] == 1


def test_timeout_raises_biller_timeout() -> None:
    def too_slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("no answer in 10 seconds", request=request)

    client = httpx.Client(transport=httpx.MockTransport(too_slow), base_url="http://electroco")
    with pytest.raises(BillerTimeout):
        ElectroCoAdapter(client=client).pay("PAY-4", Decimal("350.00"), METER)


def test_biller_down_raises_unavailable(adapter, electroco_client) -> None:
    electroco_client.post("/admin/behavior", json={"mode": "down"})
    with pytest.raises(BillerUnavailable):
        adapter.pay("PAY-5", Decimal("350.00"), METER)


def test_query_status(adapter) -> None:
    assert adapter.query_status("NEVER-SENT").status == BillerResultStatus.NOT_FOUND
    adapter.pay("PAY-6", Decimal("350.00"), METER)
    assert adapter.query_status("PAY-6").status == BillerResultStatus.CONFIRMED
