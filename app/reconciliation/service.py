from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

from app.audit.log import AuditLog
from app.events.bus import CALLBACK_FLAGGED, DomainEvent, EventBus
from app.reconciliation.models import (
    DifferenceType,
    ReconciliationItem,
    ReconciliationReport,
    SettlementFile,
)


class PaymentLookup(Protocol):
    def __call__(self) -> list: ...


class EngineLike(Protocol):
    def fail_payment(self, payment, reason: str): ...


class ReconciliationService:
    def __init__(
        self,
        payments_provider: PaymentLookup,
        engine: EngineLike,
        audit: AuditLog,
        bus: EventBus,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._payments = payments_provider
        self._engine = engine
        self._audit = audit
        self._clock = clock
        self.reports: list[ReconciliationReport] = []
        bus.subscribe(CALLBACK_FLAGGED, self._on_flagged_callback)

    def run(self, settlement: SettlementFile) -> ReconciliationReport:
        report = ReconciliationReport(
            biller=settlement.biller,
            business_date=settlement.business_date,
        )
        by_ref = {r.biller_reference: r for r in settlement.records}
        payments = self._payments()

        settled_refs = set()
        for p in payments:
            rec = by_ref.get(p.id)
            if rec is None:
                if p.status == "Unknown" and p.retry_count >= 3:
                    self._engine.fail_payment(p, "Not found in biller settlement after 3 retries")
                    report.items.append(
                        ReconciliationItem(
                            payment_id=p.id,
                            difference=DifferenceType.UNKNOWN_NOT_SETTLED,
                            note="Unknown payment failed by reconciliation; hold released",
                        )
                    )
                continue

            settled_refs.add(p.id)
            if p.status == "Failed":
                report.items.append(
                    ReconciliationItem(
                        payment_id=p.id,
                        difference=DifferenceType.FAILED_BUT_SETTLED,
                        note=f"Biller settled {rec.biller_status} but PayLink is Failed",
                    )
                )
            elif p.status in ("Completed", "Refunded"):
                report.matched += 1

        for ref in by_ref:
            if ref not in settled_refs and not any(p.id == ref for p in payments):
                report.items.append(
                    ReconciliationItem(
                        payment_id=None,
                        difference=DifferenceType.MISSING_IN_PAYLINK,
                        note=f"Settlement reference {ref} has no matching payment",
                    )
                )

        self.reports.append(report)
        self._audit.record(
            actor_id="SYSTEM",
            action="RECONCILIATION_RUN",
            entity_type="REPORT",
            entity_id=f"{settlement.biller}-{settlement.business_date}",
            reason="nightly reconciliation",
            new_value={"matched": report.matched, "items": len(report.items)},
        )
        return report

    def _on_flagged_callback(self, event: DomainEvent) -> None:
        self._audit.record(
            actor_id="SYSTEM",
            action="RECONCILIATION_FLAGGED_CALLBACK",
            entity_type="PAYMENT",
            entity_id=event.payload.get("payment_id", "unknown"),
            reason="callback flagged for support",
        )