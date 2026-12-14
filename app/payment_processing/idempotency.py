
import hashlib
import json
import threading

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


class IdempotencyConflict(Exception):
    """Raised when the same key is used with different request data."""
    pass


@dataclass
class IdempotencyRecord:
    customer_id: str
    key: str
    request_hash: str
    payment: object
    expires_at: datetime


class IdempotencyStore:
    def __init__(self, ttl_hours: int = 24):
        self.ttl = timedelta(hours=ttl_hours)
        self.records: dict[tuple[str, str], IdempotencyRecord] = {}
        self.lock = threading.RLock()

    def _hash_request(self, request: dict) -> str:
        content = json.dumps(
            request,
            sort_keys=True,
            default=str
        )
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def execute(
            self,
            customer_id: str,
            key: str,
            request: dict,
            payment_factory
    ):
        if not key or not key.strip():
            raise ValueError("Idempotency key is required")

        request_hash = self._hash_request(request)
        record_key = (customer_id, key)
        now = datetime.now(UTC)

        with self.lock:
            record = self.records.get(record_key)

            if record and record.expires_at > now:
                if record.request_hash != request_hash:
                    raise IdempotencyConflict(
                        "This idempotency key was already used "
                        "with different request data."
                    )

                return record.payment, True

            payment = payment_factory()

            self.records[record_key] = IdempotencyRecord(
                customer_id=customer_id,
                key=key,
                request_hash=request_hash,
                payment=payment,
                expires_at=now + self.ttl
            )

            return payment, False
