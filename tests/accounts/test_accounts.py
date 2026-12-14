from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.accounts.service import (
    AccountService,
    Level,
    PermissionDenied,
    PhoneAlreadyRegistered,
    Role,
    UnknownUser,
)
from app.audit.log import AuditLog

NOW = datetime(2026, 12, 14, 12, 0, 0)


def make_service():
    audit = AuditLog(clock=lambda: NOW)
    service = AccountService(audit, clock=lambda: NOW)
    return service, audit


def customer(service, phone="01000000001"):
    return service.register("Sara", phone, f"{phone}@mail.com", "secret123")


def staff(service, role, phone):
    return service.register(role.value, phone, f"{phone}@mail.com", "secret123", role=role)


def test_registration_creates_a_basic_customer_with_an_empty_wallet():
    service, _ = make_service()
    user = customer(service)
    assert user.role == Role.CUSTOMER
    assert user.level == Level.BASIC
    wallet = service.wallet_of(user.id)
    assert wallet.available == Decimal("0.00")
    assert wallet.held == Decimal("0.00")


def test_a_phone_number_can_only_be_registered_once():
    service, _ = make_service()
    customer(service)
    with pytest.raises(PhoneAlreadyRegistered):
        customer(service)


def test_the_password_is_never_stored_in_clear():
    service, _ = make_service()
    user = customer(service)
    assert "secret123" not in user.password_hash


@pytest.mark.parametrize("bad", [("", "0100", "a@b.c", "secret123"), ("S", "0100", "a@b.c", "123")])
def test_missing_fields_or_short_password_are_refused(bad):
    service, _ = make_service()
    with pytest.raises(ValueError):
        service.register(*bad)


def test_registration_is_written_to_the_audit_log():
    service, audit = make_service()
    user = customer(service)
    assert [r.action for r in audit.for_entity(user.id)] == ["USER_REGISTERED"]


def test_admin_can_verify_a_customer_and_the_change_is_audited():
    service, audit = make_service()
    user = customer(service)
    admin = staff(service, Role.ADMIN, "01000000009")
    service.upgrade_to_verified(admin.id, user.id)
    assert service.get(user.id).level == Level.VERIFIED
    record = audit.for_entity(user.id)[-1]
    assert record.actor_id == admin.id
    assert record.old_value == {"level": "BASIC"}
    assert record.new_value == {"level": "VERIFIED"}


def test_only_an_admin_can_verify():
    service, _ = make_service()
    user = customer(service)
    other = customer(service, "01000000002")
    with pytest.raises(PermissionDenied):
        service.upgrade_to_verified(other.id, user.id)
    assert service.get(user.id).level == Level.BASIC


def test_support_can_block_and_unblock_and_both_are_audited():
    service, audit = make_service()
    user = customer(service)
    support = staff(service, Role.SUPPORT, "01000000008")
    service.block(support.id, user.id, reason="suspicious activity")
    assert service.is_blocked(user.id) is True
    service.unblock(support.id, user.id, reason="checked, all fine")
    assert service.is_blocked(user.id) is False
    actions = [r.action for r in audit.for_entity(user.id)]
    assert actions == ["USER_REGISTERED", "USER_BLOCKED", "USER_UNBLOCKED"]
    assert audit.for_entity(user.id)[1].reason == "suspicious activity"


def test_a_customer_cannot_block_anyone():
    service, _ = make_service()
    user = customer(service)
    other = customer(service, "01000000002")
    with pytest.raises(PermissionDenied):
        service.block(other.id, user.id, reason="x")
    assert service.is_blocked(user.id) is False


def test_a_timed_block_ends_by_itself():
    service, _ = make_service()
    user = customer(service)
    support = staff(service, Role.SUPPORT, "01000000008")
    service.block(support.id, user.id, "velocity", until=NOW + timedelta(minutes=10))
    assert service.is_blocked(user.id, now=NOW + timedelta(minutes=9)) is True
    assert service.is_blocked(user.id, now=NOW + timedelta(minutes=11)) is False


def test_unknown_users_are_refused():
    service, _ = make_service()
    with pytest.raises(UnknownUser):
        service.get("nobody")