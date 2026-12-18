"""TopUpNet mock server: REST JSON, asynchronous.

POST /topups answers "accepted" at once. The final result is sent later to the callback URL
(minutes in real life). Use POST /admin/send-callback to send it on purpose, even twice.
"""

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="TopUpNet mock")

state: dict[str, object] = {"mode": "ok"}  # ok | reject | down
topups: dict[str, dict[str, str]] = {}


class TopUpRequest(BaseModel):
    reference: str
    phone_number: str
    amount: str
    callback_url: str


class SendCallback(BaseModel):
    reference: str
    result: str = "success"  # success | failed
    times: int = 1


@app.post("/admin/behavior")
def set_behavior(mode: str = "ok") -> dict[str, object]:
    state["mode"] = mode
    return dict(state)


@app.post("/admin/reset")
def reset() -> dict[str, str]:
    state["mode"] = "ok"
    topups.clear()
    return {"status": "reset"}


@app.post("/topups")
def create_topup(request: TopUpRequest) -> dict[str, str]:
    if state["mode"] == "down":
        raise HTTPException(status_code=503, detail="service unavailable")
    if request.reference in topups:  # same reference is never recorded twice
        return {"status": "accepted", "topupnet_ref": topups[request.reference]["topupnet_ref"]}
    if state["mode"] == "reject":
        return {"status": "rejected", "error_code": "T-INVALID-NUMBER", "message": "bad number"}
    topups[request.reference] = {
        "status": "pending",
        "topupnet_ref": f"TN-{len(topups) + 1:06d}",
        "callback_url": request.callback_url,
    }
    return {"status": "accepted", "topupnet_ref": topups[request.reference]["topupnet_ref"]}


@app.get("/topups/{reference}")
def topup_status(reference: str) -> dict[str, str]:
    record = topups.get(reference)
    if record is None:
        raise HTTPException(status_code=404, detail="not found")
    return {"status": record["status"], "topupnet_ref": record["topupnet_ref"]}


@app.post("/admin/send-callback")
def send_callback(request: SendCallback) -> dict[str, int]:
    record = topups.get(request.reference)
    if record is None:
        raise HTTPException(status_code=404, detail="not found")
    record["status"] = request.result
    sent = 0
    for _ in range(request.times):
        httpx.post(
            record["callback_url"],
            json={
                "reference": request.reference,
                "result": request.result,
                "topupnet_ref": record["topupnet_ref"],
            },
            timeout=5.0,
        )
        sent += 1
    return {"callbacks_sent": sent}
