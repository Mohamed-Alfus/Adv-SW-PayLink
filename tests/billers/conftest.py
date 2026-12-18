from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.accounts.service import AccountService, Role
from app.audit.log import AuditLog
from app.billers.aquaco.adapter import AquaCoAdapter
from app.billers.config import SERVICE_ROUTES
from app.billers.electroco.adapter import ElectroCoAdapter
from app.billers.factory import BillerAdapterFactory
from app.billers.gateway import BillerGateway
from app.billers.topupnet.adapter import TopUpNetAdapter
from app.payment_processing.engine import PaymentEngine
from mock_billers.aquaco import app as aquaco_mock
from mock_billers.electroco import app as electroco_mock
from mock_billers.topupnet import app as topupnet_mock

CALLBACK_URL = "http://testserver/callbacks/topupnet"


def _fresh(app) -> TestClient:
    client = TestClient(app)
    client.post("/admin/reset")
    return client


@pytest.fixture()
def electroco_client() -> TestClient:
    return _fresh(electroco_mock)


@pytest.fixture()
def aquaco_client() -> TestClient:
    return _fresh(aquaco_mock)


@pytest.fixture()
def topupnet_client() -> TestClient:
    return _fresh(topupnet_mock)


@pytest.fixture()
def factory(electroco_client, aquaco_client, topupnet_client) -> BillerAdapterFactory:
    factory = BillerAdapterFactory()
    factory.register("ElectroCo", lambda: ElectroCoAdapter(client=electroco_client))
    factory.register("AquaCo", lambda: AquaCoAdapter(client=aquaco_client))
    factory.register(
        "TopUpNet", lambda: TopUpNetAdapter(client=topupnet_client, callback_url=CALLBACK_URL)
    )
    return factory


@pytest.fixture()
def gateway(factory) -> BillerGateway:
    return BillerGateway(factory, dict(SERVICE_ROUTES))


@pytest.fixture()
def env(gateway):
    """A customer with 500.00 EGP, and a PaymentEngine that pays through the gateway."""
    audit = AuditLog()
    accounts = AccountService(audit)
    customer = accounts.register(
        name="Sara",
        phone="01000000009",
        email="sara@example.com",
        password="Test123456",
        role=Role.CUSTOMER,
    )
    wallet = accounts.wallet_of(customer.id)
    wallet.top_up(Decimal("500.00"), "TEST-TOPUP")
    engine = PaymentEngine(accounts, audit, biller=gateway)
    return engine, audit, wallet, customer
