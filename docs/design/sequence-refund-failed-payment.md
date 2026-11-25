# PayLink - Sequence Diagram: Refund a failed payment

A failed payment is refunded automatically: the hold is released and the payment moves Failed -> Refunded (section 2.5).
This is different from refunding a *Completed* payment, which is a separate `RefundRequest` approved by support (decision A-2, FR-27).
A payment in `Unknown` is never refunded automatically. It only reaches Failed when the biller later refuses
(callback, retry) or reconciliation finds no payment.

```mermaid
sequenceDiagram
    autonumber
    participant Src as Trigger (biller reply / callback / retry / reconciliation)
    participant PS as PaymentService
    participant P as Payment
    participant W as Wallet
    participant L as LedgerEntry
    participant AL as AuditLog
    participant N as Notification
    actor Customer

    Note over Src,PS: Payment is SentToBiller or Unknown. Money is still held.
    Src->>PS: biller refuses (or callback "failed", or retry says failed, or reconciliation finds no payment)

    PS->>P: transitionTo(Failed, failureReason)
    P-->>PS: state changed (PaymentStateChange saved)

    PS->>W: release(total, paymentRef)
    W->>L: append LedgerEntry RELEASE (availableDelta +total, heldDelta -total)
    L-->>W: saved (immutable)
    W-->>PS: LedgerEntry

    PS->>P: transitionTo(Refunded, "hold released")
    P-->>PS: state changed (final state)

    PS->>AL: write audit record (who: system, what: release, amount, why: failure reason)
    PS->>N: send SMS + push with clear failure reason
    N-->>Customer: SMS and push message

    alt SMS provider is down
        N->>N: retry after 1, 5, 15 min
        N->>N: mark UNDELIVERED if all 3 fail
        Note over P,N: Payment stays Refunded. Notification problems never change payment state.
    end

    Note over W: Result: available balance restored, held balance back to 0, no fee income and no commission were ever credited.
```
