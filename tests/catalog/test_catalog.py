from datetime import datetime
from decimal import Decimal

import pytest

from app.accounts.service import AccountService, PermissionDenied, Role
from app.audit.log import AuditLog
from app.catalog.service import (
    Biller,
    BillerAlreadyExists,
    BillerCatalog,
    BillerService,
    RequiredField,
    UnknownBiller,
)

NOW = datetime(2026, 12, 14, 12, 0, 0)


def setup():
    audit = AuditLog(clock=lambda: NOW)
    accounts = AccountService(audit, clock=lambda: NOW)
    admin = accounts.register("Admin", "0100", "a@x.com", "secret123", role=Role.ADMIN)
    customer = accounts.register("Sara", "0101", "s@x.com", "secret123")
    return BillerCatalog(accounts, audit), audit, admin, customer


def electro() -> Biller:
    service = BillerService(
        "Electricity bill", "ELECTRICITY", (RequiredField("meter_number", "Meter number"),)
    )
    return Biller("ElectroCo", "REST_JSON", Decimal("5.00"), Decimal("10000.00"), (service,))


def test_admin_adds_a_biller_and_it_appears_as_active():
    catalog, audit, admin, _ = setup()
    catalog.add(admin.id, electro())
    assert [b.name for b in catalog.list_active()] == ["ElectroCo"]
    assert audit.for_entity("ElectroCo")[0].action == "BILLER_ADDED"


def test_customers_see_the_required_fields_of_a_service():
    catalog, _, admin, _ = setup()
    catalog.add(admin.id, electro())
    field = catalog.get_active("ElectroCo").services[0].required_fields[0]
    assert field.name == "meter_number"


def test_a_customer_cannot_manage_billers():
    catalog, _, admin, customer = setup()
    with pytest.raises(PermissionDenied):
        catalog.add(customer.id, electro())
    catalog.add(admin.id, electro())
    with pytest.raises(PermissionDenied):
        catalog.disable(customer.id, "ElectroCo")
    with pytest.raises(PermissionDenied):
        catalog.edit_limits(customer.id, "ElectroCo", Decimal("10"), Decimal("500"))


def test_a_biller_name_must_be_unique():
    catalog, _, admin, _ = setup()
    catalog.add(admin.id, electro())
    with pytest.raises(BillerAlreadyExists):
        catalog.add(admin.id, electro())


def test_editing_limits_is_applied_and_audited_with_old_and_new_values():
    catalog, audit, admin, _ = setup()
    catalog.add(admin.id, electro())
    catalog.edit_limits(admin.id, "ElectroCo", Decimal("10.00"), Decimal("5000.00"))
    assert catalog.get_active("ElectroCo").min_amount == Decimal("10.00")
    record = audit.for_entity("ElectroCo")[-1]
    assert record.old_value == {"min": "5.00", "max": "10000.00"}
    assert record.new_value == {"min": "10.00", "max": "5000.00"}


def test_invalid_limits_are_refused():
    catalog, _, admin, _ = setup()
    catalog.add(admin.id, electro())
    with pytest.raises(ValueError):
        catalog.edit_limits(admin.id, "ElectroCo", Decimal("100"), Decimal("50"))
    with pytest.raises(ValueError):
        catalog.edit_limits(admin.id, "ElectroCo", Decimal("0"), Decimal("50"))


def test_a_disabled_biller_is_hidden_and_cannot_be_used():
    catalog, audit, admin, _ = setup()
    catalog.add(admin.id, electro())
    catalog.disable(admin.id, "ElectroCo")
    assert catalog.list_active() == ()
    with pytest.raises(UnknownBiller):
        catalog.get_active("ElectroCo")
    assert audit.for_entity("ElectroCo")[-1].action == "BILLER_DISABLED"


def test_a_disabled_biller_can_be_enabled_again():
    catalog, _, admin, _ = setup()
    catalog.add(admin.id, electro())
    catalog.disable(admin.id, "ElectroCo")
    catalog.enable(admin.id, "ElectroCo")
    assert [b.name for b in catalog.list_active()] == ["ElectroCo"]


def test_unknown_biller_is_refused():
    catalog, _, admin, _ = setup()
    with pytest.raises(UnknownBiller):
        catalog.disable(admin.id, "Nobody")