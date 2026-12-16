"""Module A REST API: accounts, wallet history, biller catalog, fees and audit.

Known limit: the caller is identified by the X-User-Id header. This is not real
authentication and must be replaced by tokens before any real use.
"""

import secrets
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.accounts.service import (
    AccountService,
    Level,
    PermissionDenied,
    PhoneAlreadyRegistered,
    Role,
    UnknownUser,
)
from app.audit.log import AuditLog
from app.catalog.service import (
    Biller,
    BillerAlreadyExists,
    BillerCatalog,
    BillerService,
    RequiredField,
    UnknownBiller,
)
from app.fees.calculator import FeeCalculator, FeePolicy
from app.fees.strategies import FixedFee, PercentageFee

DAILY_LIMITS = {Level.BASIC: Decimal("5000.00"), Level.VERIFIED: Decimal("30000.00")}
Actor = Annotated[str, Header(alias="X-User-Id")]
Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class AgentIn(BaseModel):
    name: str
    phone: str
    email: str
    password: str


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3)


class LimitsIn(BaseModel):
    min_amount: Money
    max_amount: Money


class FieldIn(BaseModel):
    name: str
    label: str


class ServiceIn(BaseModel):
    name: str
    service_type: str
    required_fields: list[FieldIn] = []


class BillerIn(LimitsIn):
    name: str
    protocol: str
    services: list[ServiceIn] = []


@contextmanager
def errors():
    try:
        yield
    except PermissionDenied as error:
        raise HTTPException(403, str(error)) from error
    except (UnknownUser, UnknownBiller) as error:
        raise HTTPException(404, f"not found: {error}") from error
    except (PhoneAlreadyRegistered, BillerAlreadyExists) as error:
        raise HTTPException(409, f"already exists: {error}") from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


def biller_out(biller: Biller) -> dict:
    # money is sent as text so it is never turned into a float
    limits = {"min_amount": str(biller.min_amount), "max_amount": str(biller.max_amount)}
    return asdict(biller) | limits


def _seed(accounts: AccountService, catalog: BillerCatalog) -> None:
    for user_id, role, phone in (
        ("admin", Role.ADMIN, "0000000001"),
        ("support", Role.SUPPORT, "0000000002"),
    ):
        accounts.register(
            user_id, phone, f"{user_id}@paylink.local", secrets.token_hex(16), role, user_id
        )
    for name, protocol, kind, field in (
        ("ElectroCo", "REST_JSON", "ELECTRICITY", "meter_number"),
        ("AquaCo", "SOAP_XML", "WATER", "account_number"),
        ("TopUpNet", "ASYNC_JSON", "MOBILE", "phone_number"),
    ):
        service = BillerService(name, kind, (RequiredField(field, field.replace("_", " ")),))
        catalog.add(
            "admin",
            Biller(name, protocol, Decimal("5.00"), Decimal("10000.00"), (service,)),
        )


def build_router(accounts: AccountService, audit: AuditLog) -> APIRouter:
    router = APIRouter()
    catalog = BillerCatalog(accounts, audit)
    _seed(accounts, catalog)
    fixed = FeePolicy(FixedFee(Decimal("2.50")))
    mobile = FeePolicy(PercentageFee(Decimal("0.015"), Decimal("1.00")))
    fees = FeeCalculator(
        {"ElectroCo": fixed, "AquaCo": fixed, "TopUpNet": mobile}, [], Decimal("0.40")
    )

    def caller(actor_id: str):
        try:
            return accounts.get(actor_id)
        except UnknownUser as error:
            raise HTTPException(401, "unknown caller") from error

    def require(actor_id: str, *roles: Role) -> None:
        if caller(actor_id).role not in roles:
            raise HTTPException(403, "not allowed")

    def require_self_or_staff(actor_id: str, user_id: str) -> None:
        if actor_id != user_id:
            require(actor_id, Role.ADMIN, Role.SUPPORT)
        else:
            caller(actor_id)

    def user_out(user) -> dict:
        return {
            "id": user.id,
            "name": user.name,
            "role": user.role,
            "level": user.level,
            "status": user.status,
        }

    @router.post("/agents", status_code=201)
    def register_agent(body: AgentIn, actor: Actor):
        require(actor, Role.ADMIN)
        with errors():
            return user_out(accounts.register(**body.model_dump(), role=Role.AGENT))

    @router.get("/users/{user_id}")
    def get_user(user_id: str, actor: Actor):
        require_self_or_staff(actor, user_id)
        with errors():
            return user_out(accounts.get(user_id))

    @router.get("/users/{user_id}/limits")
    def get_limits(user_id: str, actor: Actor):
        require_self_or_staff(actor, user_id)
        with errors():
            level = accounts.get(user_id).level
            return {"level": level, "daily_limit": str(DAILY_LIMITS[level])}

    @router.post("/users/{user_id}/verify")
    def verify_user(user_id: str, actor: Actor):
        caller(actor)
        with errors():
            return user_out(accounts.upgrade_to_verified(actor, user_id))

    @router.post("/users/{user_id}/block")
    def block_user(user_id: str, body: ReasonIn, actor: Actor):
        caller(actor)
        with errors():
            return user_out(accounts.block(actor, user_id, body.reason))

    @router.post("/users/{user_id}/unblock")
    def unblock_user(user_id: str, body: ReasonIn, actor: Actor):
        caller(actor)
        with errors():
            return user_out(accounts.unblock(actor, user_id, body.reason))

    @router.get("/wallets/{user_id}/history")
    def wallet_history(user_id: str, actor: Actor):
        require_self_or_staff(actor, user_id)
        with errors():
            if accounts.get(user_id).role not in (Role.CUSTOMER, Role.AGENT):
                raise HTTPException(404, "this user has no wallet")
            return [
                {
                    "type": e.entry_type,
                    "amount": str(e.amount),
                    "reference": e.reference,
                    "created_at": e.created_at,
                }
                for e in accounts.wallet_of(user_id).entries
            ]

    @router.get("/billers")
    def list_billers():
        return [biller_out(b) for b in catalog.list_active()]

    @router.get("/billers/{name}")
    def get_biller(name: str):
        with errors():
            return biller_out(catalog.get_active(name))

    @router.post("/admin/billers", status_code=201)
    def add_biller(body: BillerIn, actor: Actor):
        caller(actor)
        services = tuple(
            BillerService(
                s.name,
                s.service_type,
                tuple(RequiredField(f.name, f.label) for f in s.required_fields),
            )
            for s in body.services
        )
        biller = Biller(body.name, body.protocol, body.min_amount, body.max_amount, services)
        with errors():
            return biller_out(catalog.add(actor, biller))

    @router.put("/admin/billers/{name}/limits")
    def edit_limits(name: str, body: LimitsIn, actor: Actor):
        caller(actor)
        with errors():
            new = catalog.edit_limits(actor, name, body.min_amount, body.max_amount)
            return biller_out(new)

    @router.post("/admin/billers/{name}/disable")
    def disable_biller(name: str, actor: Actor):
        caller(actor)
        with errors():
            return biller_out(catalog.disable(actor, name))

    @router.post("/admin/billers/{name}/enable")
    def enable_biller(name: str, actor: Actor):
        caller(actor)
        with errors():
            return biller_out(catalog.enable(actor, name))

    @router.get("/fees/quote")
    def fee_quote(
        biller: str,
        amount: Annotated[Decimal, Query(gt=0, max_digits=12, decimal_places=2)],
        by_agent: bool = False,
    ):
        with errors():
            catalog.get_active(biller)
            try:
                q = fees.quote(biller, amount, datetime.now(UTC).date(), by_agent)
            except KeyError as error:
                raise HTTPException(404, "no fee rule for this biller") from error
        return {
            "amount": str(q.amount),
            "fee": str(q.fee),
            "total": str(q.total),
            "agent_commission": str(q.agent_commission),
        }

    @router.get("/audit/{entity_id}")
    def audit_trail(entity_id: str, actor: Actor):
        require(actor, Role.ADMIN, Role.SUPPORT)
        records = [asdict(r) for r in audit.for_entity(entity_id)]
        for r in records:
            if r.get("amount") is not None:
                r["amount"] = str(r["amount"])
        return records

    return router
