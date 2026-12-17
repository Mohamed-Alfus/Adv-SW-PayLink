# Pattern note: Adapter + Factory (Biller Integration)


## 1. The problem

Every biller speaks a different protocol: ElectroCo REST JSON, AquaCo XML with other field names
and error codes, TopUpNet asynchronous JSON with a callback, and ElectroCo changes its API in
version 2 (piasters, signed requests). Payment Processing must not know any of that, and adding a
biller must not touch existing modules (hard case 8, NFR-4).

## 2. Code before

Payment Processing held one in-memory biller and called it directly:

```python
# app/payment_processing/engine.py (before)
self.biller = biller or MockBiller()
...
future = _BILLER_EXECUTOR.submit(
    self.biller.pay,
    payment_id=payment.id, service_id=payment.service_id, amount=payment.total,
)
```

A real second biller would have forced `if biller == "AquaCo": ...` branches into the engine, and the
engine sent `amount + fee` to the biller.

## 3. AI refactoring prompt and answer **(yours)**

Prompt (replace with the exact text you used):

```text
Role: Software architect.
Context: PayLink, FastAPI, modular monolith. PaymentEngine calls biller.pay(payment_id,
service_id, amount) and understands COMPLETED / FAILED / UNKNOWN. Billers: ElectroCo (REST JSON),
AquaCo (XML over HTTP, 2-4 s), TopUpNet (async: "accepted", then callback).
Constraints: Adapter + Factory; adding a biller touches only the biller module and configuration;
Decimal EGP at the boundary; timeouts become Unknown; engine code must not know protocols.
Output format: Python files for the interface, three adapters, a factory, and tests first.
```

Answer (summary): a `BillerAdapter` protocol (`inquire`, `pay`, `query_status`), one adapter per
biller, `BillerAdapterFactory.register/for_biller`, a `BillerGateway` that routes a `service_id`
to an adapter and translates results, and a callback handler for TopUpNet.

## 4. My critique of the answer **(yours, check each point)**

1. The first contract `pay(reference, amount, fields)` did not match how the existing engine calls
   billers (`pay(payment_id, service_id, amount)`). It was designed before reading the teammates'
   code. Fix: a thin `BillerGateway` with the engine's signature instead of changing the engine.
2. While writing the AquaCo adapter I found the engine passed `payment.total` (amount + fee) to the
   biller. AquaCo rejects payments above the bill amount, and the fee is PayLink's income. Fix:
   send `payment.amount`. A test checks the biller receives `350.00`, not `352.50`.
3. An asynchronous biller needs a fourth outcome. The engine raised "Unexpected biller response".
   Fix: a `PENDING` result keeps the payment in SentToBiller until the callback.
4. A gateway test read ElectroCo's v1 storage format and broke when v2 landed. Fix: tests outside the
   ElectroCo folder use a protocol-independent mock endpoint (`/admin/amounts`).
5. Weight: Protocol + Factory + Gateway is three layers for three billers. Kept because hard case 8
   asks for cheap onboarding, but it is more than the minimum.
6. A 503 or timeout is treated as Unknown, not Failed: after a request is sent we cannot be sure the
   biller did not take it. Refunding automatically would risk paying twice.

## 5. Final code

```python
# app/billers/factory.py
class BillerAdapterFactory:
    def register(self, biller_name, builder): self._builders[biller_name] = builder
    def for_biller(self, biller_name): ...   # raises UnknownBiller

# app/billers/registry.py  (the one place to touch when a biller is added, plus config.py)
factory.register("AquaCo", lambda: aquaco)
```

Adding a biller = a new `app/billers/<name>/adapter.py`, one line in `registry.py`, one line in
`config.py` (`SERVICE_ROUTES`). Proven by `test_new_biller_is_added_without_changing_existing_modules`.

## 6. Pattern to folder table

| Pattern | Where |
|---|---|
| Adapter | `app/billers/electroco/adapter.py`, `app/billers/aquaco/adapter.py`, `app/billers/topupnet/adapter.py` (interface in `app/billers/base.py`) |
| Factory | `app/billers/factory.py`, `app/billers/registry.py` |
| Gateway (translates for the engine) | `app/billers/gateway.py` |
| Callback handling | `app/billers/callbacks.py` |
