from dataclasses import FrozenInstanceError
from datetime import datetime
from decimal import Decimal

import pytest

from app.audit.log import AuditLog

FIXED = datetime(2026, 12, 14, 10, 30, 0)


def make_log() -> AuditLog:
    return AuditLog(clock=lambda: FIXED)


def test_record_keeps_who_when_why_and_the_amount():
    log = make_log()
    record = log.record(
        actor_id="u1",
        action="HOLD",
        entity_type="PAYMENT",
        entity_id="p1",
        reason="payment started",
        amount=Decimal("352.50"),
    )
    assert record.actor_id == "u1"
    assert record.created_at == FIXED
    assert record.reason == "payment started"
    assert record.amount == Decimal("352.50")
    assert log.records == (record,)


def test_old_and_new_values_are_stored_for_admin_changes():
    log = make_log()
    record = log.record(
        "admin1", "FEE_CHANGED", "SETTING", "fee", "new tariff",
        old_value={"fee": "2.50"}, new_value={"fee": "3.00"},
    )
    assert record.old_value == {"fee": "2.50"}
    assert record.new_value == {"fee": "3.00"}


def test_a_record_cannot_be_edited():
    log = make_log()
    record = log.record("u1", "X", "USER", "u1", "why")
    with pytest.raises(FrozenInstanceError):
        record.reason = "changed"


def test_the_log_cannot_be_changed_from_outside():
    log = make_log()
    log.record("u1", "X", "USER", "u1", "why")
    assert isinstance(log.records, tuple)
    assert not hasattr(log, "delete")
    assert not hasattr(log, "update")


def test_changing_the_dict_you_passed_does_not_change_the_record():
    log = make_log()
    old = {"fee": "2.50"}
    record = log.record("a", "X", "SETTING", "fee", "why", old_value=old)
    old["fee"] = "999"
    assert record.old_value == {"fee": "2.50"}


def test_records_of_one_entity_can_be_listed():
    log = make_log()
    log.record("u1", "A", "USER", "u1", "why")
    log.record("u1", "B", "USER", "u2", "why")
    assert [r.action for r in log.for_entity("u2")] == ["B"]