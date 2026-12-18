from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.audit.log import AuditLog
from app.events.bus import EventBus
from app.reconciliation.models import (
    DifferenceType,
    SettlementFile,
    SettlementRecord,
)
from app.reconciliation.service import ReconciliationService


class FakeEngine:
    def __init__(self):
        self.failed = []

    def fail_payment(self, payment, reason):
        self.failed.append((payment.id, reason))
        payment.status = "Failed"


def test_matched_payment_counts():
    p = SimpleNamespace(id="p1", status="Completed", retry_count=0)
    svc = ReconciliationService(lambda: [p], FakeEngine(), AuditLog(), EventBus())
    report = svc.run(
        SettlementFile(
            "ElectroCo",
            date(2026, 12, 17),
            "f.csv",
            (SettlementRecord("p1", Decimal("350.00"), "PAID"),),
        )
    )
    assert report.matched == 1
    assert report.items == []


def test_failed_but_settled_is_flagged():
    p = SimpleNamespace(id="p1", status="Failed", retry_count=0)
    svc = ReconciliationService(lambda: [p], FakeEngine(), AuditLog(), EventBus())
    report = svc.run(
        SettlementFile(
            "ElectroCo",
            date(2026, 12, 17),
            "f.csv",
            (SettlementRecord("p1", Decimal("350.00"), "PAID"),),
        )
    )
    assert report.items[0].difference == DifferenceType.FAILED_BUT_SETTLED


def test_unknown_after_3_retries_missing_from_settlement_becomes_failed():
    p = SimpleNamespace(id="p1", status="Unknown", retry_count=3)
    engine = FakeEngine()
    svc = ReconciliationService(lambda: [p], engine, AuditLog(), EventBus())
    report = svc.run(SettlementFile("ElectroCo", date(2026, 12, 17), "f.csv", ()))
    assert report.items[0].difference == DifferenceType.UNKNOWN_NOT_SETTLED
    assert engine.failed == [("p1", "Not found in biller settlement after 3 retries")]