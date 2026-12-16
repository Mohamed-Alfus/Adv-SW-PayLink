import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.accounts.service import AccountService
from app.api.module_a import build_router
from app.audit.log import AuditLog

ADMIN = {"X-User-Id": "admin"}
SUPPORT = {"X-User-Id": "support"}


@pytest.fixture
def setup():
    audit = AuditLog()
    accounts = AccountService(audit)
    app = FastAPI()
    app.include_router(build_router(accounts, audit))
    user = accounts.register("Sara", "0100", "s@x.com", "secret123")
    return TestClient(app), accounts, user, {"X-User-Id": user.id}


def test_user_sees_own_profile_and_limit_but_not_others(setup):
    client, _, user, me = setup
    assert client.get(f"/users/{user.id}", headers=me).json()["level"] == "BASIC"
    assert client.get(f"/users/{user.id}/limits", headers=me).json()["daily_limit"] == "5000.00"
    assert client.get("/users/admin", headers=me).status_code == 403


def test_only_admin_verifies(setup):
    client, _, user, me = setup
    url = f"/users/{user.id}/verify"
    assert client.post(url, headers=me).status_code == 403
    assert client.post(url, headers=ADMIN).json()["level"] == "VERIFIED"


def test_support_blocks_unblocks_and_it_is_audited(setup):
    client, _, user, _ = setup
    body = {"reason": "suspicious"}
    url = f"/users/{user.id}"
    assert client.post(f"{url}/block", json=body, headers=SUPPORT).json()["status"] == "BLOCKED"
    assert client.post(f"{url}/unblock", json=body, headers=SUPPORT).json()["status"] == "ACTIVE"
    actions = [r["action"] for r in client.get(f"/audit/{user.id}", headers=SUPPORT).json()]
    assert actions == ["USER_REGISTERED", "USER_BLOCKED", "USER_UNBLOCKED"]


def test_history_lists_ledger_entries(setup):
    client, accounts, user, me = setup
    accounts.wallet_of(user.id).top_up(__import__("decimal").Decimal("50.00"), "t1")
    history = client.get(f"/wallets/{user.id}/history", headers=me).json()
    assert [(h["type"], h["amount"]) for h in history] == [("TOPUP", "50.00")]


def test_admin_registers_an_agent(setup):
    client, _, _, me = setup
    body = {"name": "A", "phone": "0111", "email": "a@x.com", "password": "secret123"}
    assert client.post("/agents", json=body, headers=me).status_code == 403
    assert client.post("/agents", json=body, headers=ADMIN).json()["role"] == "AGENT"
    assert client.post("/agents", json=body, headers=ADMIN).status_code == 409


def test_catalog_add_edit_disable_enable(setup):
    client, _, _, me = setup
    assert len(client.get("/billers").json()) == 3
    body = {"name": "NetCo", "protocol": "BATCH_CSV", "min_amount": "5", "max_amount": "900"}
    assert client.post("/admin/billers", json=body, headers=me).status_code == 403
    assert client.post("/admin/billers", json=body, headers=ADMIN).status_code == 201
    limits = {"min_amount": "10", "max_amount": "800"}
    url = "/admin/billers/NetCo"
    assert client.put(f"{url}/limits", json=limits, headers=ADMIN).status_code == 200
    client.post(f"{url}/disable", headers=ADMIN)
    assert client.get("/billers/NetCo").status_code == 404
    client.post(f"{url}/enable", headers=ADMIN)
    assert client.get("/billers/NetCo").json()["max_amount"] == "800"


def test_fee_quote(setup):
    client = setup[0]
    quote = client.get("/fees/quote?biller=ElectroCo&amount=350.00&by_agent=true").json()
    assert (quote["fee"], quote["total"], quote["agent_commission"]) == ("2.50", "352.50", "1.00")
    assert client.get("/fees/quote?biller=Nobody&amount=10").status_code == 404


def test_unknown_caller_is_refused(setup):
    client = setup[0]
    assert client.get("/users/admin", headers={"X-User-Id": "ghost"}).status_code == 401
