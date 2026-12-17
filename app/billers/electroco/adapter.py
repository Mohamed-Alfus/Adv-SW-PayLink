"""Adapter for ElectroCo API v2 (REST, JSON).

What changed from v1 (and stays inside this file): camelCase field names, amounts in piasters
(integers) instead of pounds, and every request signed with HMAC-SHA256. The rest of PayLink
still sees Decimal EGP and the same BillerAdapter interface.
"""

import hashlib
import hmac
import json
import time
from decimal import ROUND_HALF_UP, Decimal

import httpx

from app.billers.base import (
    BillerInquiryError,
    BillerResult,
    BillerResultStatus,
    BillerTimeout,
    BillerUnavailable,
    BillInquiry,
)

DEFAULT_SECRET = "dev-secret"


def to_piasters(amount: Decimal) -> int:
    """350.00 EGP -> 35000 piasters. Refuses amounts that are not whole piasters."""
    piasters = amount * 100
    if piasters != piasters.to_integral_value():
        raise ValueError(f"{amount} EGP is not a whole number of piasters")
    return int(piasters)


def from_piasters(piasters: int) -> Decimal:
    return (Decimal(piasters) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class ElectroCoAdapter:
    def __init__(self, client: httpx.Client, secret: str = DEFAULT_SECRET) -> None:
        self._client = client
        self._secret = secret.encode()

    def inquire(self, fields: dict[str, str]) -> BillInquiry:
        meter = fields.get("meter_number")
        if not meter:
            raise BillerInquiryError("meter_number is required")
        response = self._request("POST", "/v2/inquiry", {"meterNumber": meter})
        if response.status_code == 404:
            raise BillerInquiryError("bill not found for this meter number")
        if response.status_code != 200:
            raise BillerInquiryError(f"ElectroCo inquiry failed ({response.status_code})")
        return BillInquiry(amount=from_piasters(response.json()["amountDuePiasters"]))

    def pay(self, reference: str, amount: Decimal, fields: dict[str, str]) -> BillerResult:
        payload = {
            "reference": reference,
            "meterNumber": fields.get("meter_number", ""),
            "amountPiasters": to_piasters(amount),
        }
        response = self._request("POST", "/v2/payments", payload)
        if response.status_code >= 500 or response.status_code == 401:
            raise BillerUnavailable(f"ElectroCo answered {response.status_code}")
        return self._to_result(response.json())

    def query_status(self, reference: str) -> BillerResult:
        response = self._request("GET", f"/v2/payments/{reference}")
        if response.status_code == 404:
            return BillerResult(status=BillerResultStatus.NOT_FOUND)
        if response.status_code >= 500 or response.status_code == 401:
            raise BillerUnavailable(f"ElectroCo answered {response.status_code}")
        return self._to_result(response.json())

    def _request(
        self, method: str, url: str, payload: dict[str, object] | None = None
    ) -> httpx.Response:
        body = b""
        if payload:
            body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        timestamp = str(int(time.time()))
        signature = hmac.new(
            self._secret, timestamp.encode() + b"." + body, hashlib.sha256
        ).hexdigest()
        headers = {
            "Content-Type": "application/json",
            "X-Timestamp": timestamp,
            "X-Signature": signature,
        }
        try:
            return self._client.request(method, url, content=body, headers=headers)
        except httpx.TimeoutException as exc:
            raise BillerTimeout("ElectroCo did not answer in time") from exc
        except httpx.TransportError as exc:
            raise BillerUnavailable("ElectroCo is unreachable") from exc

    @staticmethod
    def _to_result(data: dict[str, str]) -> BillerResult:
        if data.get("status") == "PAID":
            return BillerResult(
                status=BillerResultStatus.CONFIRMED, biller_reference=data.get("electrocoRef")
            )
        return BillerResult(
            status=BillerResultStatus.REFUSED,
            error_code=data.get("errorCode"),
            message=data.get("message"),
        )
