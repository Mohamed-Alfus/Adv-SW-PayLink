"""AquaCo mock server: SOAP-style XML over HTTP, slow (2 to 4 s), different field names.

Operations (POST /soap): GetBill, PayBill, GetPayment.
Result codes: 0 ok, 101 amount above the bill, 205 bill closed, 404 not found.
Behaviour can be changed on purpose with POST /admin/behavior (ok | refuse | delay | down).
"""

import asyncio
import os
import random
import xml.etree.ElementTree as ET

from fastapi import FastAPI, Request, Response
from pydantic import BaseModel

app = FastAPI(title="AquaCo mock")

BILLS = {"WATER-1001": "80.00", "WATER-1002": "145.75"}
LATENCY_MIN = float(os.getenv("AQUACO_LATENCY_MIN", "0"))  # compose sets 2
LATENCY_MAX = float(os.getenv("AQUACO_LATENCY_MAX", "0"))  # compose sets 4
state: dict[str, object] = {"mode": "ok", "delay_seconds": 0.0}
payments: dict[str, dict[str, str]] = {}


class Behavior(BaseModel):
    mode: str = "ok"
    delay_seconds: float = 0.0


def _reply(operation: str, code: str, **fields: str) -> Response:
    envelope = ET.Element("Envelope")
    body = ET.SubElement(envelope, "Body")
    op = ET.SubElement(body, f"{operation}Response")
    ET.SubElement(op, "ResultCode").text = code
    for name, value in fields.items():
        ET.SubElement(op, name).text = value
    return Response(ET.tostring(envelope, encoding="utf-8"), media_type="text/xml")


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


@app.get("/admin/stats")
def stats() -> dict[str, int]:
    return {"payments_received": len(payments)}


@app.post("/soap")
async def soap(request: Request) -> Response:
    if state["mode"] == "down":
        return Response("service unavailable", status_code=503)
    if state["mode"] == "delay":
        await asyncio.sleep(float(state["delay_seconds"]))
    elif LATENCY_MAX > 0:
        await asyncio.sleep(random.uniform(LATENCY_MIN, LATENCY_MAX))

    root = ET.fromstring(await request.body())
    body = root.find("Body")
    if body is None or len(body) == 0:
        return _reply("Fault", "400", ResultText="empty request")
    operation = body[0]
    name = operation.tag

    if name == "GetBill":
        amount = BILLS.get(operation.findtext("BillNo", ""))
        if amount is None:
            return _reply(name, "404", ResultText="bill not found")
        return _reply(name, "0", BillAmount=amount)

    if name == "PayBill":
        reference = operation.findtext("Reference", "")
        if reference in payments:  # same reference is never recorded twice
            return _reply(name, "0", TxnId=payments[reference]["TxnId"])
        if state["mode"] == "refuse":
            return _reply(name, "205", ResultText="bill closed")
        bill = BILLS.get(operation.findtext("BillNo", ""))
        amount = operation.findtext("Amount", "0")
        if bill is not None and float(amount) > float(bill):  # mock only; adapter uses Decimal
            return _reply(name, "101", ResultText="amount above the bill amount")
        payments[reference] = {"TxnId": f"AQ-{len(payments) + 1:06d}"}
        return _reply(name, "0", TxnId=payments[reference]["TxnId"])

    if name == "GetPayment":
        record = payments.get(operation.findtext("Reference", ""))
        if record is None:
            return _reply(name, "404", ResultText="payment not found")
        return _reply(name, "0", TxnId=record["TxnId"])

    return _reply("Fault", "400", ResultText="unknown operation")
