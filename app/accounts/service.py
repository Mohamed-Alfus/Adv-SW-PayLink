import hashlib
import secrets
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from app.audit.log import AuditLog
from app.wallet.ledger import Wallet


class Role(StrEnum):
    CUSTOMER = "CUSTOMER"
    AGENT = "AGENT"
    ADMIN = "ADMIN"
    SUPPORT = "SUPPORT"


class Level(StrEnum):
    BASIC = "BASIC"
    VERIFIED = "VERIFIED"


class Status(StrEnum):
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"


class PhoneAlreadyRegistered(Exception):
    pass


class PermissionDenied(Exception):
    pass


class UnknownUser(Exception):
    pass


@dataclass
class User:
    id: str
    name: str
    phone: str
    email: str
    password_hash: str
    role: Role
    level: Level = Level.BASIC
    status: Status = Status.ACTIVE
    blocked_until: datetime | None = None  # None while BLOCKED means until support unblocks


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return f"{salt}${digest.hex()}"


class AccountService:
    def __init__(
        self,
        audit: AuditLog,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._audit = audit
        self._clock = clock
        self._users: dict[str, User] = {}
        self._wallets: dict[str, Wallet] = {}

    def register(
        self,
        name: str,
        phone: str,
        email: str,
        password: str,
        role: Role = Role.CUSTOMER,
        user_id: str | None = None,
    ) -> User:
        if not (name and phone and email and password):
            raise ValueError("name, phone, email and password are required")
        if len(password) < 6:
            raise ValueError("password must be at least 6 characters")
        if any(u.phone == phone for u in self._users.values()):
            raise PhoneAlreadyRegistered(phone)
        user = User(
            id=user_id or str(uuid.uuid4()),
            name=name,
            phone=phone,
            email=email,
            password_hash=_hash_password(password),
            role=role,
        )
        self._users[user.id] = user
        if role in (Role.CUSTOMER, Role.AGENT):
            self._wallets[user.id] = Wallet(wallet_id=f"wallet-{user.id}")
        self._audit.record(
            actor_id=user.id,
            action="USER_REGISTERED",
            entity_type="USER",
            entity_id=user.id,
            reason="registration",
            new_value={"role": role.value, "level": user.level.value},
        )
        return user

    def get(self, user_id: str) -> User:
        try:
            return self._users[user_id]
        except KeyError:
            raise UnknownUser(user_id) from None

    def wallet_of(self, user_id: str) -> Wallet:
        self.get(user_id)
        return self._wallets[user_id]

    def upgrade_to_verified(self, actor_id: str, user_id: str) -> User:
        self._require(actor_id, {Role.ADMIN})
        user = self.get(user_id)
        old = {"level": user.level.value}
        user.level = Level.VERIFIED
        self._audit.record(
            actor_id=actor_id,
            action="USER_VERIFIED",
            entity_type="USER",
            entity_id=user_id,
            reason="verification approved by admin",
            old_value=old,
            new_value={"level": user.level.value},
        )
        return user

    def block(
        self,
        actor_id: str,
        user_id: str,
        reason: str,
        until: datetime | None = None,
    ) -> User:
        self._require(actor_id, {Role.SUPPORT, Role.ADMIN})
        user = self.get(user_id)
        old = {"status": user.status.value}
        user.status = Status.BLOCKED
        user.blocked_until = until
        self._audit.record(
            actor_id=actor_id,
            action="USER_BLOCKED",
            entity_type="USER",
            entity_id=user_id,
            reason=reason,
            old_value=old,
            new_value={"status": user.status.value},
        )
        return user

    def unblock(self, actor_id: str, user_id: str, reason: str) -> User:
        self._require(actor_id, {Role.SUPPORT, Role.ADMIN})
        user = self.get(user_id)
        old = {"status": user.status.value}
        user.status = Status.ACTIVE
        user.blocked_until = None
        self._audit.record(
            actor_id=actor_id,
            action="USER_UNBLOCKED",
            entity_type="USER",
            entity_id=user_id,
            reason=reason,
            old_value=old,
            new_value={"status": user.status.value},
        )
        return user

    def is_blocked(self, user_id: str, now: datetime | None = None) -> bool:
        user = self.get(user_id)
        if user.status != Status.BLOCKED:
            return False
        if user.blocked_until is None:
            return True
        return user.blocked_until > (now or self._clock())

    def _require(self, actor_id: str, allowed: set[Role]) -> None:
        actor = self.get(actor_id)
        if actor.role not in allowed:
            raise PermissionDenied(f"{actor.role.value} cannot do this")
