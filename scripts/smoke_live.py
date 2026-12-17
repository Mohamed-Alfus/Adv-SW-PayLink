"""Live check of the biller integration against the running stack.

Start the stack first:   docker compose up --build
Then run:                python scripts/smoke_live.py

It pays through ElectroCo, AquaCo and TopUpNet, sends the TopUpNet callback twice, makes AquaCo
refuse, and makes ElectroCo answer slowly. Each line prints what the brief expects.
"""

import time
import uuid

import httpx

APP = "http://localhost:8000"
ELECTROCO = "http://localhost:9001"
AQUACO = "http://localhost:9002"
TOPUPNET = "http://localhost:9003"


def main() -> None:
    app = httpx.Client(base_url=APP, timeout=30)
    phone = f"010{uuid.uuid4().int % 10**8:08d}"
    body = {"name": "Smoke", "phone": phone, "email": "smoke@example.com", "password": "Test123456"}
    customer = app.post("/customers", json=body).json()
    cid = customer["customer_id"]
    app.post(f"/wallets/{cid}/top-up", json={"amount": "1000.00"})

    def pay(service: str, amount: str, fee: str) -> dict:
        return app.post(
            "/payments",
            headers={"Idempotency-Key": str(uuid.uuid4())},
            json={"customer_id": cid, "service_id": service, "amount": amount, "fee": fee},
        ).json()

    def wallet() -> dict:
        data = app.get(f"/wallets/{cid}").json()
        return {"available": data["available_balance"], "held": data["held_balance"]}

    for mock in (ELECTROCO, AQUACO):
        httpx.post(f"{mock}/admin/reset")
    httpx.post(f"{TOPUPNET}/admin/reset")

    print("ElectroCo      expect Completed :", pay("ELECTRICITY", "350.00", "2.50")["status"])
    print("AquaCo         expect Completed :", pay("WATER", "80.00", "2.50")["status"])
    topup = pay("MOBILE", "100.00", "1.50")
    print("TopUpNet       expect SentToBiller :", topup["status"], wallet())
    sent = httpx.post(
        f"{TOPUPNET}/admin/send-callback",
        json={"reference": topup["payment_id"], "result": "success", "times": 2},
    ).json()
    final = app.get(f"/payments/{topup['payment_id']}").json()["status"]
    print("2 callbacks    expect Completed once :", sent, final, wallet())

    httpx.post(f"{AQUACO}/admin/behavior", json={"mode": "refuse"})
    refused = pay("WATER", "80.00", "2.50")
    print("AquaCo refuses expect Failed + hold released :", refused["status"], wallet())
    httpx.post(f"{AQUACO}/admin/behavior", json={"mode": "ok"})

    httpx.post(f"{ELECTROCO}/admin/behavior", json={"mode": "delay", "delay_seconds": 12})
    started = time.time()
    slow = pay("ELECTRICITY", "100.00", "2.50")
    print(
        "ElectroCo 12 s expect Unknown, money held :",
        slow["status"],
        f"after {time.time() - started:.0f}s",
        wallet(),
    )
    httpx.post(f"{ELECTROCO}/admin/reset")


if __name__ == "__main__":
    main()
