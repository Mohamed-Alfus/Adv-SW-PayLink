"""Adapter for TopUpNet (REST JSON, asynchronous).

pay() only gets "accepted". The final answer ("success" or "failed") arrives later on our
callback URL (see app/billers/callbacks.py).
"""

from decimal import Decimal

import httpx

from app.billers.base import (
    BillerInquiryError,
    BillerResult,
    BillerResultStatus,
    BillerTimeout,
    BillerUnavailable,
    BillInquiry,
)


class TopUpNetAdapter:
    def __init__(self, client: httpx.Client, callback_url: str) -> None:
        self._client = client
        self._callback_url = callback_url

    def inquire(self, fields: dict[str, str]) -> BillInquiry:
        # Mobile top-up has no bill: the customer chooses the amount.
        if not fields.get("phone_number"):
            raise BillerInquiryError("phone_number is required")
        return BillInquiry(amount=Decimal(fields.get("amount", "0")))

    def pay(self, reference: str, amount: Decimal, fields: dict[str, str]) -> BillerResult:
        body = {
            "reference": reference,
            "phone_number": fields.get("phone_number", ""),
            "amount": str(amount),
            "callback_url": self._callback_url,
        }
        response = self._request("POST", "/topups", json=body)
        if response.status_code >= 500:
            raise BillerUnavailable(f"TopUpNet answered {response.status_code}")
        data = response.json()
        if data.get("status") == "accepted":
            return BillerResult(
                status=BillerResultStatus.ACCEPTED_PENDING,
                biller_reference=data.get("topupnet_ref"),
            )
        return BillerResult(
            status=BillerResultStatus.REFUSED,
            error_code=data.get("error_code"),
            message=data.get("message"),
        )

    def query_status(self, reference: str) -> BillerResult:
        response = self._request("GET", f"/topups/{reference}")
        if response.status_code == 404:
            return BillerResult(status=BillerResultStatus.NOT_FOUND)
        if response.status_code >= 500:
            raise BillerUnavailable(f"TopUpNet answered {response.status_code}")
        data = response.json()
        if data["status"] == "success":
            return BillerResult(
                status=BillerResultStatus.CONFIRMED, biller_reference=data.get("topupnet_ref")
            )
        if data["status"] == "failed":
            return BillerResult(
                status=BillerResultStatus.REFUSED, error_code=data.get("error_code")
            )
        return BillerResult(status=BillerResultStatus.ACCEPTED_PENDING)

    def _request(self, method: str, url: str, **kwargs: object) -> httpx.Response:
        try:
            return self._client.request(method, url, **kwargs)
        except httpx.TimeoutException as exc:
            raise BillerTimeout("TopUpNet did not answer in time") from exc
        except httpx.TransportError as exc:
            raise BillerUnavailable("TopUpNet is unreachable") from exc
