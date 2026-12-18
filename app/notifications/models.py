from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class Channel(StrEnum):
    SMS = "SMS"
    PUSH = "PUSH"
    EMAIL = "EMAIL"


class NotificationStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    UNDELIVERED = "UNDELIVERED"


@dataclass
class Notification:
    id: str
    user_id: str
    payment_id: str
    channel: Channel
    message: str
    status: NotificationStatus = NotificationStatus.PENDING
    attempts: int = 0
    next_retry_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def mark_sent(self) -> None:
        self.status = NotificationStatus.SENT
        self.next_retry_at = None

    def mark_undelivered(self) -> None:
        self.status = NotificationStatus.UNDELIVERED
        self.next_retry_at = None