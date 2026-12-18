"""Adapter for AquaCo (SOAP-style XML over HTTP, 2 to 4 seconds, own field names and codes)."""

import xml.etree.ElementTree as ET  # only parses answers of our own mock biller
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

# AquaCo result codes -> readable error codes for the customer message
ERROR_CODES = {
    "101": "AMOUNT_EXCEEDS_BILL",
    "205": "BILL_CLOSED",
    "404": "BILL_NOT_FOUND",
}


def _envelope(operation: str, **fields: str) -> bytes:
    envelope = ET.Element("Envelope")
    body = ET.SubElement(envelope, "Body")
    op = ET.SubElement(body, operation)
    for name, value in fields.items():
        ET.SubElement(op, name).text = value
    return ET.tostring(envelope, encoding="utf-8")


class AquaCoAdapter:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def inquire(self, fields: dict[str, str]) -> BillInquiry:
        bill_no = fields.get("bill_number")
        if not bill_no:
            raise BillerInquiryError("bill_number is required")
        root = self._call("GetBill", BillNo=bill_no)
        if root.findtext(".//ResultCode") != "0":
            raise BillerInquiryError(self._error_code(root))
        return BillInquiry(amount=Decimal(root.findtext(".//BillAmount", "0")))

    def pay(self, reference: str, amount: Decimal, fields: dict[str, str]) -> BillerResult:
        root = self._call(
            "PayBill",
            BillNo=fields.get("bill_number", ""),
            Reference=reference,
            Amount=str(amount),
        )
        if root.findtext(".//ResultCode") == "0":
            return BillerResult(
                status=BillerResultStatus.CONFIRMED, biller_reference=root.findtext(".//TxnId")
            )
        return BillerResult(
            status=BillerResultStatus.REFUSED,
            error_code=self._error_code(root),
            message=root.findtext(".//ResultText"),
        )

    def query_status(self, reference: str) -> BillerResult:
        root = self._call("GetPayment", Reference=reference)
        code = root.findtext(".//ResultCode")
        if code == "0":
            return BillerResult(
                status=BillerResultStatus.CONFIRMED, biller_reference=root.findtext(".//TxnId")
            )
        if code == "404":
            return BillerResult(status=BillerResultStatus.NOT_FOUND)
        return BillerResult(
            status=BillerResultStatus.REFUSED, error_code=self._error_code(root)
        )

    def _call(self, operation: str, **fields: str) -> ET.Element:
        try:
            response = self._client.post(
                "/soap",
                content=_envelope(operation, **fields),
                headers={"Content-Type": "text/xml"},
            )
        except httpx.TimeoutException as exc:
            raise BillerTimeout("AquaCo did not answer in time") from exc
        except httpx.TransportError as exc:
            raise BillerUnavailable("AquaCo is unreachable") from exc
        if response.status_code >= 500:
            raise BillerUnavailable(f"AquaCo answered {response.status_code}")
        try:
            return ET.fromstring(response.content)
        except ET.ParseError as exc:
            raise BillerUnavailable("AquaCo sent an unreadable answer") from exc

    @staticmethod
    def _error_code(root: ET.Element) -> str:
        code = root.findtext(".//ResultCode", "")
        return ERROR_CODES.get(code, f"AQ-{code}")
