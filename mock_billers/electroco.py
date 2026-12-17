"""ElectroCo mock server (API v2): camelCase, piasters, signed requests.

Can be told to refuse, delay or go down on purpose with POST /admin/behavior.
"""

import asyncio
import hashlib
import hmac
import os

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel

app = FastAPI(title="ElectroCo mock v2")

SECRET = os.getenv("ELECTROCO_SECRET", "dev-secret").encode()
BILLS_PIASTERS = {"12345678": 35000, "87654321": 12050}
state: dict[str, object] = {"mode": "ok", "delay_seconds": 0.0}
payments: dict[str, dict[str, object]] = {}


class Behavior(BaseModel):
    mode: str = "ok"  # ok | refuse | delay | down
    delay_seconds: float = 0.0


def _check_signature(request: Request, body: bytes) -> None:
    timestamp = request.headers.get("X-Timestamp", "")
    signature = request.headers.get("X-Signature", "")
    expected = hmac.new(SECRET, timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    if not timestamp or not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401, detail="invalid signature")


@app.post("/admin/behavior")
def set_behavior(behavior: Behavior) -> dict[str, object]:
    state["mode"] = behavior.mode
    state["delay_seconds"] = behavior.delay_seconds
    return dict(state)


@app.post("/admin/reset")
def reset() -> dict[str, str]:
    state.update({"mode": "ok", "delay_seconds": 0.0})
    payments.clear()
    return {"status": "reset"}


@app.get("/admin/payments")
def raw_payments() -> dict[str, dict[str, object]]:
    return payments


@app.get("/admin/amounts")
def amounts() -> dict[str, str]:
    """Amount in EGP the biller received per reference (same shape in every API version)."""
    return {ref: f"{record['amountPiasters'] / 100:.2f}" for ref, record in payments.items()}


@app.get("/admin/stats")
def stats() -> dict[str, int]:
    return {"payments_received": len(payments)}


@app.post("/v2/inquiry")
async def inquiry(request: Request) -> dict[str, object]:
    body = await request.body()
    _check_signature(request, body)
    meter = (await request.json())["meterNumber"]
    amount = BILLS_PIASTERS.get(meter)
    if amount is None:
        raise HTTPException(status_code=404, detail="bill not found")
    return {"meterNumber": meter, "amountDuePiasters": amount}


@app.post("/v2/payments")
async def pay(request: Request, response: Response) -> dict[str, object]:
    body = await request.body()
    _check_signature(request, body)
    if state["mode"] == "down":
        response.status_code = 503
        return {"status": "ERROR", "message": "service unavailable"}
    if state["mode"] == "delay":
        await asyncio.sleep(float(state["delay_seconds"]))
    data = await request.json()
    if data["reference"] in payments:  # same reference is never recorded twice
        return payments[data["reference"]]
    if state["mode"] == "refuse":
        return {"status": "REFUSED", "errorCode": "E-BILL-CLOSED", "message": "bill closed"}
    record = {
        "status": "PAID",
        "electrocoRef": f"EC-{len(payments) + 1:06d}",
        "amountPiasters": data["amountPiasters"],
    }
    payments[data["reference"]] = record
    return record


@app.get("/v2/payments/{reference}")
async def payment_status(reference: str, request: Request) -> dict[str, object]:
    _check_signature(request, await request.body())
    if reference not in payments:
        raise HTTPException(status_code=404, detail="not found")
    return payments[reference]
