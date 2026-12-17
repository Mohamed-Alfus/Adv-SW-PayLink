from decimal import Decimal

import pytest

from app.billers.base import BillerInquiryError, BillerResultStatus, BillerUnavailable
from app.billers.topupnet.adapter import TopUpNetAdapter

PHONE = {"phone_number": "01012345678"}


@pytest.fixture()
def adapter(topupnet_client) -> TopUpNetAdapter:
    return TopUpNetAdapter(client=topupnet_client, callback_url="http://app/callbacks/topupnet")


def test_pay_is_only_accepted_not_completed(adapter) -> None:
    result = adapter.pay("PAY-T1", Decimal("100.00"), PHONE)
    assert result.status == BillerResultStatus.ACCEPTED_PENDING
    assert result.biller_reference.startswith("TN-")


def test_inquiry_requires_phone_number(adapter) -> None:
    with pytest.raises(BillerInquiryError):
        adapter.inquire({})


def test_rejected_number_is_refused(adapter, topupnet_client) -> None:
    topupnet_client.post("/admin/behavior", params={"mode": "reject"})
    result = adapter.pay("PAY-T2", Decimal("100.00"), PHONE)
    assert result.status == BillerResultStatus.REFUSED
    assert result.error_code == "T-INVALID-NUMBER"


def test_biller_down_raises_unavailable(adapter, topupnet_client) -> None:
    topupnet_client.post("/admin/behavior", params={"mode": "down"})
    with pytest.raises(BillerUnavailable):
        adapter.pay("PAY-T3", Decimal("100.00"), PHONE)


def test_query_status_follows_the_biller(adapter, monkeypatch, topupnet_client) -> None:
    import mock_billers.topupnet as mock

    monkeypatch.setattr(mock.httpx, "post", lambda *args, **kwargs: None)
    assert adapter.query_status("PAY-T4").status == BillerResultStatus.NOT_FOUND
    adapter.pay("PAY-T4", Decimal("100.00"), PHONE)
    assert adapter.query_status("PAY-T4").status == BillerResultStatus.ACCEPTED_PENDING
    topupnet_client.post("/admin/send-callback", json={"reference": "PAY-T4", "result": "success"})
    assert adapter.query_status("PAY-T4").status == BillerResultStatus.CONFIRMED
