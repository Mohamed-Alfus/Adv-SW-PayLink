"""Asynchronous callbacks from TopUpNet (FR-14, hard case 6).

TopUpNet first answers "accepted", then calls us minutes later with "success" or "failed".
Duplicates and late callbacks must never move money twice: they are ignored and logged,
and suspicious ones are flagged for support (matches the biller_callbacks table).
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel


class TopUpNetCallback(BaseModel):
    reference: str  # the payment id we sent as the unique reference
    result: str  # "success" or "failed"
    topupnet_ref: str | None = None
    error_code: str | None = None


@dataclass
class CallbackRecord:
    payment_id: str
    result: str
    ignored: bool
    flagged_for_support: bool
    note: str
    received_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class PaymentNotFound(Exception):
    pass


class CallbackHandler:
    def __init__(self, engine, payment_lookup: Callable[[str], object | None]) -> None:
        self._engine = engine
        self._lookup = payment_lookup
        self._lock = threading.Lock()  # two callbacks at the same moment must apply once
        self.records: list[CallbackRecord] = []

    def handle(self, callback: TopUpNetCallback) -> CallbackRecord:
        if callback.result not in ("success", "failed"):
            raise ValueError("result must be 'success' or 'failed'")

        with self._lock:
            payment = self._lookup(callback.reference)
            if payment is None:
                raise PaymentNotFound(callback.reference)

            if payment.status in ("SentToBiller", "Unknown"):
                if callback.result == "success":
                    self._engine.complete_payment(payment)
                else:
                    reason = f"TopUpNet reported failure ({callback.error_code or 'no code'})"
                    self._engine.fail_payment(payment, reason)
                return self._record(payment, callback, False, False, "applied")

            return self._ignore(payment, callback)

    def _ignore(self, payment, callback: TopUpNetCallback) -> CallbackRecord:
        status = payment.status
        same_outcome = (status == "Completed" and callback.result == "success") or (
            status in ("Failed", "Refunded") and callback.result == "failed"
        )
        # A duplicate with the same outcome is harmless. A contradicting or unexpected
        # callback (e.g. "success" for a Failed payment) is flagged for support.
        flagged = not same_outcome
        note = f"ignored: payment already {status}"
        return self._record(payment, callback, True, flagged, note)

    def _record(
        self, payment, callback: TopUpNetCallback, ignored: bool, flagged: bool, note: str
    ) -> CallbackRecord:
        record = CallbackRecord(payment.id, callback.result, ignored, flagged, note)
        self.records.append(record)
        self._engine.audit.record(
            actor_id="TOPUPNET",
            action="BILLER_CALLBACK_IGNORED" if ignored else "BILLER_CALLBACK_APPLIED",
            entity_type="PAYMENT",
            entity_id=payment.id,
            reason=f"TopUpNet callback '{callback.result}': {note}",
            new_value={"status": payment.status, "flagged_for_support": flagged},
        )
        return record


def build_callbacks_router(handler: CallbackHandler) -> APIRouter:
    router = APIRouter(prefix="/callbacks", tags=["billers"])

    @router.post("/topupnet")
    def topupnet_callback(callback: TopUpNetCallback) -> dict[str, object]:
        try:
            record = handler.handle(callback)
        except PaymentNotFound as error:
            raise HTTPException(status_code=404, detail="Payment not found") from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {
            "payment_id": record.payment_id,
            "ignored": record.ignored,
            "flagged_for_support": record.flagged_for_support,
            "note": record.note,
        }

    return router
