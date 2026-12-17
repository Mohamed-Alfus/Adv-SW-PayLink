# ADR 0002: How the modules communicate (Biller Integration side)

- Status: Accepted (proposed by the Billers owner; confirm numbering and the event-bus part with the Platform owner)
- Date: 2026-12-17

## Context

PayLink is a modular monolith (layered, one process). Payment Processing must pay bills through
billers that speak different protocols (ElectroCo REST JSON, AquaCo XML over HTTP, TopUpNet
asynchronous JSON with a callback). Three facts drive the decision:

1. Paying a bill is a synchronous step of the payment flow: the engine needs the answer (or a timeout)
   to decide Completed, Failed or Unknown.
2. TopUpNet answers "accepted" first and calls us later, so one flow is also inbound and asynchronous.
3. The brief asks us to evolve Notifications and Reconciliation to an event-driven style, and
   ElectroCo v2 must only change the ElectroCo integration (NFR-4).

## Options

| | Option A: direct in-process calls through narrow interfaces | Option B: in-process event bus for everything | Option C: biller integration as a separate service (REST or broker) |
|---|---|---|---|
| How | Engine calls `BillerGateway.pay(...)`; gateway asks the factory for an adapter | Engine publishes `PaymentRequested`, biller module consumes and publishes `BillerResponded` | Engine calls a biller service over HTTP or a queue |
| Latency / timeouts | Simple: one call, one 10 s timeout, result returned directly | Needs correlation ids and our own timeout logic | Extra network hop and a second timeout to manage |
| Consistency | Easy to keep hold, call and state change in one flow | Harder: money held while waiting for an event that may never come | Hardest: distributed failure modes on the money path |
| Testing | Plain unit tests with fakes | Needs bus test helpers | Needs containers or contract tests |
| Change isolation (NFR-4) | Good: engine only knows the gateway and `BillerResponse` | Good | Good, but heavy for the same benefit |
| Operational cost | None | Low | Higher: another deployable, health checks, versioning |

## Decision

- **Synchronous payment path: Option A.** `payment_processing` depends only on `BillerGateway`
  (`pay`, `check_payment`) and the `BillerResponse` values COMPLETED, FAILED, UNKNOWN, PENDING.
  The gateway selects an adapter through `BillerAdapterFactory` using the routes in configuration.
  Adapters raise `BillerTimeout` or `BillerUnavailable`; the gateway turns them into
  `TimeoutError` or `ConnectionError`, which the engine already maps to **Unknown**.
- **Inbound asynchronous path: an HTTP endpoint plus a handler.** `POST /callbacks/topupnet` calls
  `CallbackHandler`, which applies the result through the engine under a lock and records duplicates
  as ignored (and suspicious ones as flagged for support).
- **Events are reserved for what the brief asks to evolve** (Notifications, Reconciliation).
  The money path stays synchronous so a hold is never left waiting for a message.

## Consequences

- Good: simple to reason about and to test; the ElectroCo v2 change touched only 5 files, all in
  Biller Integration or its configuration; no change in `payment_processing` was needed for it.
- Good: a biller outage is isolated: one adapter fails, payments to other billers continue (NFR-3).
- Cost: the gateway is one more layer; `BillerResponse` still lives in `mock_biller.py` and should be
  moved to `base.py` when the in-memory MockBiller is removed.
- Risk accepted: a 503 or timeout is treated as Unknown (money stays held, never refunded
  automatically) until the retries (1, 5, 15 min) or reconciliation decide.
- If Notifications/Reconciliation move to a broker, the engine publishes events after the state change
  commits; the billers module is not affected.
