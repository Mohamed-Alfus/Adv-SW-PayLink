from decimal import Decimal

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.accounts.service import (
    AccountService,
    PhoneAlreadyRegistered,
    Role,
)
from app.api.module_a import build_router
from app.audit.log import AuditLog
from app.billers.callbacks import CallbackHandler, build_callbacks_router
from app.billers.wiring import build_biller_from_env
from app.payment_processing.engine import PaymentEngine
from app.payment_processing.idempotency import (
    IdempotencyConflict,
    IdempotencyStore,
)
from app.payment_processing.models import Payment

app = FastAPI(title="PayLink", version="0.4.0")


# Initialize services
audit = AuditLog()
accounts = AccountService(audit)
payment_engine = PaymentEngine(accounts, audit, biller=build_biller_from_env())
idempotency_store = IdempotencyStore()

# Temporary in-memory storage
payments = {}


# Request models
class CustomerRequest(BaseModel):
    name: str
    phone: str
    email: str
    password: str


class TopUpRequest(BaseModel):
    amount: Decimal = Field(gt=0)


class PaymentRequest(BaseModel):
    customer_id: str
    service_id: str
    amount: Decimal = Field(gt=0)
    fee: Decimal = Field(ge=0)


# Health endpoint
@app.get("/health")
def health():
    return {"status": "ok"}


# Register customer
@app.post("/customers")
def register_customer(request: CustomerRequest):
    try:
        user = accounts.register(
            name=request.name,
            phone=request.phone,
            email=request.email,
            password=request.password,
            role=Role.CUSTOMER,
        )

        return {
            "customer_id": user.id,
            "name": user.name,
            "phone": user.phone,
            "message": "Customer registered successfully",
        }

    except PhoneAlreadyRegistered as error:
        raise HTTPException(
            status_code=409,
            detail="Phone already registered",
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error


# View wallet
@app.get("/wallets/{customer_id}")
def get_wallet(customer_id: str):
    try:
        wallet = accounts.wallet_of(customer_id)

        return {
            "customer_id": customer_id,
            "available_balance": str(wallet.available),
            "held_balance": str(wallet.held),
        }

    except Exception as error:
        raise HTTPException(
            status_code=404,
            detail="Customer wallet not found",
        ) from error


# Top up wallet (development/testing only)
@app.post("/wallets/{customer_id}/top-up")
def top_up_wallet(customer_id: str, request: TopUpRequest):
    try:
        wallet = accounts.wallet_of(customer_id)

        entry = wallet.top_up(
            request.amount,
            reference=f"TEST-TOPUP-{customer_id}",
        )

        return {
            "customer_id": customer_id,
            "amount_added": str(entry.amount),
            "available_balance": str(wallet.available),
            "message": "Wallet funded successfully",
        }

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error


# Create payment with idempotency protection
@app.post("/payments")
def create_payment(
    request: PaymentRequest,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
    ),
):
    try:
        if accounts.is_blocked(request.customer_id):
            raise HTTPException(
                status_code=403,
                detail="Customer account is blocked",
            )

        request_data = request.model_dump(mode="json")

        payment, duplicate = idempotency_store.execute(
            customer_id=request.customer_id,
            key=idempotency_key,
            request=request_data,
            payment_factory=lambda: Payment(
                customer_id=request.customer_id,
                service_id=request.service_id,
                amount=request.amount,
                fee=request.fee,
            ),
        )

        if not duplicate:
            payments[payment.id] = payment
            payment_engine.process_with_biller(payment)

        return {
            "payment_id": payment.id,
            "reference": payment.reference,
            "customer_id": payment.customer_id,
            "service_id": payment.service_id,
            "amount": str(payment.amount),
            "fee": str(payment.fee),
            "total": str(payment.total),
            "status": payment.status,
            "failure_reason": payment.failure_reason,
            "duplicate_request": duplicate,
        }

    except IdempotencyConflict as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Payment processing failed",
        ) from error


# Get payment
@app.get("/payments/{payment_id}")
def get_payment(payment_id: str):
    payment = payments.get(payment_id)

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found",
        )

    return {
        "payment_id": payment.id,
        "reference": payment.reference,
        "customer_id": payment.customer_id,
        "service_id": payment.service_id,
        "amount": str(payment.amount),
        "fee": str(payment.fee),
        "total": str(payment.total),
        "status": payment.status,
        "failure_reason": payment.failure_reason,
    }


app.include_router(build_router(accounts, audit))

callback_handler = CallbackHandler(payment_engine, payments.get)
app.include_router(build_callbacks_router(callback_handler))