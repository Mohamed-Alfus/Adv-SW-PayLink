"""The payment engine paying through the biller gateway: hard cases 2, 3 and 8."""

from decimal import Decimal

import httpx

from app.billers.base import BillerResult, BillerResultStatus, BillInquiry
from app.billers.electroco.adapter import ElectroCoAdapter
from app.billers.gateway import BillerGateway
from app.payment_processing.models import Payment


def make_payment(customer, service_id: str, amount: str = "100.00", fee: str = "2.50", **fields):
    return Payment(
        customer_id=customer.id,
        service_id=service_id,
        amount=Decimal(amount),
        fee=Decimal(fee),
        request_fields=fields,
    )


def test_electricity_payment_completes_and_charges_wallet(env) -> None:
    engine, _, wallet, customer = env
    payment = engine.process_with_biller(make_payment(customer, "ELECTRICITY"))
    assert payment.status == "Completed"
    assert wallet.available == Decimal("397.50")
    assert wallet.held == Decimal("0.00")
    assert payment.biller_transaction_id.startswith("EC-")


def test_biller_receives_bill_amount_not_amount_plus_fee(env, electroco_client) -> None:
    engine, _, _, customer = env
    payment = engine.process_with_biller(make_payment(customer, "ELECTRICITY", "350.00", "2.50"))
    received = electroco_client.get("/admin/amounts").json()[payment.id]
    assert received == "350.00"  # not 352.50: the fee is PayLink's own income


# Hard case 3: AquaCo refuses with an error code
def test_aquaco_refusal_fails_payment_and_releases_hold(env, aquaco_client) -> None:
    engine, _, wallet, customer = env
    aquaco_client.post("/admin/behavior", json={"mode": "refuse"})
    payment = engine.process_with_biller(
        make_payment(customer, "WATER", "80.00", bill_number="WATER-1001")
    )
    assert payment.status == "Failed"
    assert "BILL_CLOSED" in payment.failure_reason  # clear reason for the customer SMS
    assert wallet.available == Decimal("500.00")  # hold released
    assert wallet.held == Decimal("0.00")


def test_aquaco_rejects_amount_above_the_bill(env) -> None:
    engine, _, wallet, customer = env
    payment = engine.process_with_biller(
        make_payment(customer, "WATER", "100.00", bill_number="WATER-1001")
    )
    assert payment.status == "Failed"
    assert "AMOUNT_EXCEEDS_BILL" in payment.failure_reason
    assert wallet.available == Decimal("500.00")


# Hard case 2 (biller side): no answer in time -> Unknown, money stays held
def test_timeout_makes_payment_unknown_and_keeps_money_held(env, factory) -> None:
    engine, _, wallet, customer = env

    def too_slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("no answer", request=request)

    slow_client = httpx.Client(transport=httpx.MockTransport(too_slow), base_url="http://electroco")
    slow = ElectroCoAdapter(client=slow_client)
    factory.register("ElectroCo", lambda: slow)

    payment = engine.process_with_biller(make_payment(customer, "ELECTRICITY"))
    assert payment.status == "Unknown"
    assert wallet.held == Decimal("102.50")  # never refunded automatically


def test_biller_down_makes_payment_unknown(env, electroco_client) -> None:
    engine, _, wallet, customer = env
    electroco_client.post("/admin/behavior", json={"mode": "down"})
    payment = engine.process_with_biller(make_payment(customer, "ELECTRICITY"))
    assert payment.status == "Unknown"
    assert wallet.held == Decimal("102.50")


def test_one_biller_down_does_not_affect_another(env, electroco_client) -> None:
    engine, _, _, customer = env
    electroco_client.post("/admin/behavior", json={"mode": "down"})
    water = engine.process_with_biller(
        make_payment(customer, "WATER", "80.00", bill_number="WATER-1001")
    )
    assert water.status == "Completed"  # NFR-3


def test_topupnet_payment_waits_for_callback(env) -> None:
    engine, _, wallet, customer = env
    payment = engine.process_with_biller(
        make_payment(customer, "MOBILE", "100.00", "1.50", phone_number="01012345678")
    )
    assert payment.status == "SentToBiller"
    assert wallet.held == Decimal("101.50")  # still held until the callback


def test_unconfigured_service_fails_and_releases_hold(env) -> None:
    engine, _, wallet, customer = env
    payment = engine.process_with_biller(make_payment(customer, "INTERNET"))
    assert payment.status == "Failed"
    assert wallet.available == Decimal("500.00")


def test_status_checker_maps_biller_answers(env, gateway) -> None:
    engine, _, _, customer = env
    paid = engine.process_with_biller(make_payment(customer, "ELECTRICITY"))
    assert gateway.check_payment(paid) == "COMPLETED"
    never_sent = make_payment(customer, "ELECTRICITY")
    assert gateway.check_payment(never_sent) == "UNKNOWN"  # biller has no record: wait


# Hard case 8: a brand new biller needs only a new adapter + configuration
class InternetCoAdapter:
    def inquire(self, fields: dict[str, str]) -> BillInquiry:
        return BillInquiry(amount=Decimal("200.00"))

    def pay(self, reference: str, amount: Decimal, fields: dict[str, str]) -> BillerResult:
        return BillerResult(status=BillerResultStatus.CONFIRMED, biller_reference="IC-1")

    def query_status(self, reference: str) -> BillerResult:
        return BillerResult(status=BillerResultStatus.CONFIRMED, biller_reference="IC-1")


def test_new_biller_is_added_without_changing_existing_modules(env, factory) -> None:
    engine, _, wallet, customer = env
    factory.register("InternetCo", InternetCoAdapter)  # 1. the new integration
    routes = {"INTERNET": "InternetCo"}  # 2. configuration
    engine.biller = BillerGateway(factory, routes)

    payment = engine.process_with_biller(make_payment(customer, "INTERNET", "200.00", "2.00"))
    assert payment.status == "Completed"
    assert wallet.available == Decimal("298.00")

