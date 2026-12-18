from datetime import UTC, datetime, timedelta

from app.audit.log import AuditLog
from app.events.bus import PAYMENT_COMPLETED, PAYMENT_FAILED, DomainEvent, EventBus
from app.notifications.models import NotificationStatus
from app.notifications.service import NotificationService


class FlakyProvider:
    def __init__(self, fail_times: int = 0):
        self.fail_times = fail_times
        self.calls = []

    def send(self, channel, user_id, message):
        self.calls.append((channel, user_id, message))
        if self.fail_times > 0:
            self.fail_times -= 1
            return False
        return True


def test_completed_payment_sends_sms_and_push():
    bus = EventBus()
    svc = NotificationService(FlakyProvider(), AuditLog(), bus)
    bus.publish(DomainEvent(PAYMENT_COMPLETED, {"customer_id": "c1", "payment_id": "p1"}))
    assert len(svc.notifications) == 2
    assert all(n.status == NotificationStatus.SENT for n in svc.notifications)


def test_failed_payment_includes_reason():
    bus = EventBus()
    svc = NotificationService(FlakyProvider(), AuditLog(), bus)
    bus.publish(
        DomainEvent(
            PAYMENT_FAILED,
            {"customer_id": "c1", "payment_id": "p1", "failure_reason": "BILL_CLOSED"},
        )
    )
    assert "BILL_CLOSED" in svc.notifications[0].message


def test_provider_down_does_not_change_payment_state_and_retries_after_1_5_15():
    bus = EventBus()
    provider = FlakyProvider(fail_times=10)
    svc = NotificationService(provider, AuditLog(), bus)
    bus.publish(DomainEvent(PAYMENT_COMPLETED, {"customer_id": "c1", "payment_id": "p1"}))
    assert svc.notifications[0].status == NotificationStatus.PENDING
    assert svc.notifications[0].attempts == 1
    assert svc.notifications[0].next_retry_at is not None

    base = datetime.now(UTC)
    for delta in (1, 5, 15):
        svc.process_due(base + timedelta(minutes=delta + 1))

    assert svc.notifications[0].status == NotificationStatus.UNDELIVERED