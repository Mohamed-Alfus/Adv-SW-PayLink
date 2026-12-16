from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal


@dataclass(frozen=True)
class AuditRecord:
    """Who did what, when and why. Records are never edited or deleted."""

    actor_id: str
    action: str
    entity_type: str
    entity_id: str
    reason: str
    created_at: datetime
    amount: Decimal | None = None
    old_value: dict | None = None
    new_value: dict | None = None


def _utc_now() -> datetime:
    return datetime.now(UTC)


class AuditLog:
    """Append-only audit log. Nothing here can change or remove a record."""

    def __init__(self, clock: Callable[[], datetime] = _utc_now) -> None:
        self._clock = clock
        self._records: list[AuditRecord] = []

    @property
    def records(self) -> tuple[AuditRecord, ...]:
        return tuple(self._records)

    def record(
        self,
        actor_id: str,
        action: str,
        entity_type: str,
        entity_id: str,
        reason: str,
        amount: Decimal | None = None,
        old_value: dict | None = None,
        new_value: dict | None = None,
    ) -> AuditRecord:
        record = AuditRecord(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            reason=reason,
            created_at=self._clock(),
            amount=amount,
            old_value=dict(old_value) if old_value is not None else None,
            new_value=dict(new_value) if new_value is not None else None,
        )
        self._records.append(record)
        return record

    def for_entity(self, entity_id: str) -> tuple[AuditRecord, ...]:
        return tuple(r for r in self._records if r.entity_id == entity_id)
