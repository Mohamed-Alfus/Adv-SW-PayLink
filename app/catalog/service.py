from dataclasses import dataclass, field, replace
from decimal import Decimal

from app.accounts.service import AccountService, PermissionDenied, Role
from app.audit.log import AuditLog


class UnknownBiller(Exception):
    pass


class BillerAlreadyExists(Exception):
    pass


@dataclass(frozen=True)
class RequiredField:
    name: str  # for example "meter_number"
    label: str


@dataclass(frozen=True)
class BillerService:
    name: str
    service_type: str  # ELECTRICITY, WATER, MOBILE, INTERNET
    required_fields: tuple[RequiredField, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Biller:
    name: str
    protocol: str  # REST_JSON, SOAP_XML, ASYNC_JSON, BATCH_CSV
    min_amount: Decimal
    max_amount: Decimal
    services: tuple[BillerService, ...] = field(default_factory=tuple)
    active: bool = True


class BillerCatalog:
    """Admins manage billers; customers only see the active ones."""

    def __init__(self, accounts: AccountService, audit: AuditLog) -> None:
        self._accounts = accounts
        self._audit = audit
        self._billers: dict[str, Biller] = {}

    def add(self, actor_id: str, biller: Biller) -> Biller:
        self._require_admin(actor_id)
        if biller.name in self._billers:
            raise BillerAlreadyExists(biller.name)
        if biller.min_amount <= 0 or biller.max_amount < biller.min_amount:
            raise ValueError("amount limits are not valid")
        self._billers[biller.name] = biller
        self._audit.record(
            actor_id, "BILLER_ADDED", "BILLER", biller.name, "new biller",
            new_value={"active": True, "min": str(biller.min_amount),
                       "max": str(biller.max_amount)},
        )
        return biller

    def edit_limits(
        self, actor_id: str, name: str, min_amount: Decimal, max_amount: Decimal
    ) -> Biller:
        self._require_admin(actor_id)
        old = self._get(name)
        if min_amount <= 0 or max_amount < min_amount:
            raise ValueError("amount limits are not valid")
        new = replace(old, min_amount=min_amount, max_amount=max_amount)
        self._billers[name] = new
        self._audit.record(
            actor_id, "BILLER_EDITED", "BILLER", name, "limits changed",
            old_value={"min": str(old.min_amount), "max": str(old.max_amount)},
            new_value={"min": str(new.min_amount), "max": str(new.max_amount)},
        )
        return new

    def disable(self, actor_id: str, name: str) -> Biller:
        return self._set_active(actor_id, name, False, "BILLER_DISABLED")

    def enable(self, actor_id: str, name: str) -> Biller:
        return self._set_active(actor_id, name, True, "BILLER_ENABLED")

    def list_active(self) -> tuple[Biller, ...]:
        return tuple(b for b in self._billers.values() if b.active)

    def get_active(self, name: str) -> Biller:
        biller = self._get(name)
        if not biller.active:
            raise UnknownBiller(f"{name} is not available")
        return biller

    def _set_active(self, actor_id: str, name: str, active: bool, action: str) -> Biller:
        self._require_admin(actor_id)
        old = self._get(name)
        new = replace(old, active=active)
        self._billers[name] = new
        self._audit.record(
            actor_id, action, "BILLER", name, "status changed",
            old_value={"active": old.active}, new_value={"active": new.active},
        )
        return new

    def _get(self, name: str) -> Biller:
        try:
            return self._billers[name]
        except KeyError:
            raise UnknownBiller(name) from None

    def _require_admin(self, actor_id: str) -> None:
        if self._accounts.get(actor_id).role != Role.ADMIN:
            raise PermissionDenied("only an admin can manage billers")