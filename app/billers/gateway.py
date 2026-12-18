"""Bridge between the Payment Processing engine and the biller adapters.

The engine calls biller.pay(payment_id, service_id, amount) and understands
BillerResponse(COMPLETED / FAILED / UNKNOWN / PENDING). The gateway picks the right adapter
and translates in both directions, so the engine never sees a biller protocol.
"""

from decimal import Decimal

from app.billers.base import (
    BillerResultStatus,
    BillerTimeout,
    BillerUnavailable,
)
from app.billers.factory import BillerAdapterFactory, UnknownBiller
from app.billers.mock_biller import BillerResponse, BillerStatus


class BillerGateway:
    def __init__(self, factory: BillerAdapterFactory, routes: dict[str, str]) -> None:
        self._factory = factory
        self._routes = routes

    def pay(
        self,
        payment_id: str,
        service_id: str,
        amount: Decimal,
        fields: dict[str, str] | None = None,
    ) -> BillerResponse:
        try:
            adapter = self._factory.for_biller(self._routes[service_id])
        except (KeyError, UnknownBiller):
            # The request never reached a biller, so releasing the hold is safe.
            return BillerResponse(
                transaction_id="",
                status=BillerStatus.FAILED,
                message=f"No biller is configured for service '{service_id}'",
            )

        try:
            result = adapter.pay(payment_id, amount, fields or {})
        except BillerTimeout as exc:
            raise TimeoutError(str(exc)) from exc  # engine moves the payment to Unknown
        except BillerUnavailable as exc:
            raise ConnectionError(str(exc)) from exc  # engine moves the payment to Unknown

        if result.status == BillerResultStatus.CONFIRMED:
            return BillerResponse(result.biller_reference or "", BillerStatus.COMPLETED, "paid")
        if result.status == BillerResultStatus.ACCEPTED_PENDING:
            return BillerResponse(
                result.biller_reference or "",
                BillerStatus.PENDING,
                "accepted, waiting for callback",
            )
        reason = result.message or "Biller refused the payment"
        if result.error_code:
            reason = f"{reason} ({result.error_code})"
        return BillerResponse("", BillerStatus.FAILED, reason)

    def check_payment(self, payment) -> str:
        """Used by the Unknown-payment retries: returns COMPLETED, FAILED or UNKNOWN."""
        try:
            adapter = self._factory.for_biller(self._routes[payment.service_id])
            result = adapter.query_status(payment.id)
        except (KeyError, UnknownBiller, BillerTimeout, BillerUnavailable):
            return "UNKNOWN"
        if result.status == BillerResultStatus.CONFIRMED:
            return "COMPLETED"
        if result.status == BillerResultStatus.REFUSED:
            return "FAILED"
        # Still pending, or the biller has no record: wait for reconciliation, never refund.
        return "UNKNOWN"
