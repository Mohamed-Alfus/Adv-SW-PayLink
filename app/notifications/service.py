import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from app.audit.log import AuditLog
from app.events.bus import (
    PAYMENT_COMPLETED,
    PAYMENT_FAILED,
    DomainEvent,
    EventBus,
)
from app.notifications.models import Channel, Notification, NotificationStatus

RETRY_DELAYS_MINUTES = (1, 5, 15)
MAX_ATTEMPTS = len(RETRY_DELAYS_MINUTES)


class NotificationProvider(Protocol):
    def send(self, channel: Channel, user_id: str, message: str) -> bool: ...


class NotificationService:
    def __init__(
        self,
        provider: NotificationProvider,
        audit: AuditLog,
        bus: EventBus,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        retry_delays: tuple[int, ...] = RETRY_DELAYS_MINUTES,
    ) -> None:
        self._provider = provider
        self._audit = audit
        self._clock = clock
        self._retry_delays = retry_delays
        self.notifications: list[Notification] = []
        bus.subscribe(PAYMENT_COMPLETED, self._on_payment_completed)
        bus.subscribe(PAYMENT_FAILED, self._on_payment_failed)

    def _on_payment_completed(self, event: DomainEvent) -> None:
        self._create_and_send(
            user_id=event.payload["customer_id"],
            payment_id=event.payload["payment_id"],
            message=f"Payment {event.payload['payment_id']} completed successfully.",
        )

    def _on_payment_failed(self, event: DomainEvent) -> None:
        reason = event.payload.get("failure_reason", "unknown reason")
        self._create_and_send(
            user_id=event.payload["customer_id"],
            payment_id=event.payload["payment_id"],
            message=f"Payment {event.payload['payment_id']} failed: {reason}",
        )

    def _create_and_send(self, user_id: str, payment_id: str, message: str) -> None:
        for channel in (Channel.SMS, Channel.PUSH):
            n = Notification(
                id=str(uuid.uuid4()),
                user_id=user_id,
                payment_id=payment_id,
                channel=channel,
                message=message,
            )
            self.notifications.append(n)
            self._attempt_send(n)

    def _attempt_send(self, n: Notification) -> bool:
        n.attempts += 1
        ok = self._provider.send(n.channel, n.user_id, n.message)
        if ok:
            n.mark_sent()
            self._audit.record(
                actor_id="SYSTEM",
                action="NOTIFICATION_SENT",
                entity_type="NOTIFICATION",
                entity_id=n.id,
                reason=f"{n.channel} delivered on attempt {n.attempts}",
                new_value={"status": n.status.value, "attempts": n.attempts},
            )
            return True
        self._schedule_or_fail(n)
        return False

    def _schedule_or_fail(self, n: Notification) -> None:
        if n.attempts >= MAX_ATTEMPTS:
            n.mark_undelivered()
            self._audit.record(
                actor_id="SYSTEM",
                action="NOTIFICATION_UNDELIVERED",
                entity_type="NOTIFICATION",
                entity_id=n.id,
                reason="all retries failed",
                new_value={"status": n.status.value, "attempts": n.attempts},
            )
            return
        delay = self._retry_delays[n.attempts - 1]
        n.next_retry_at = self._clock() + timedelta(minutes=delay)

    def process_due(self, now: datetime | None = None) -> int:
        now = now or self._clock()
        processed = 0
        for n in self.notifications:
            if (
                n.status == NotificationStatus.PENDING
                and n.next_retry_at is not None
                and n.next_retry_at <= now
            ):
                self._attempt_send(n)
                processed += 1
        return processed