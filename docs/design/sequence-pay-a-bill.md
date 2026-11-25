# PayLink - Sequence Diagram: Pay a bill

Class and state names match `domain-class.md` and the payment states of section 2.5 of the brief
(Initiated, FundsHeld, SentToBiller, Completed, Failed, Unknown, Rejected, Refunded).
The bill inquiry (FR-8) happens before this flow; the customer pays using the amount, fee and total it showed.

```mermaid
sequenceDiagram
    autonumber
    actor Customer
    participant API as REST API
    participant PS as PaymentService
    participant FC as FraudChecker
    participant W as Wallet
    participant F as BillerAdapterFactory
    participant BA as BillerAdapter
    participant Biller as Biller (mock)
    participant N as Notification
    participant AL as AuditLog

    Customer->>API: POST /payments (service, fields, amount, Idempotency-Key)
    API->>PS: pay(request, idempotencyKey)

    PS->>PS: check IdempotencyRecord (customer + key)
    alt key already used, same request
        PS-->>API: original Payment result
        API-->>Customer: original result (no new payment)
    else key already used, different request
        PS-->>API: 409 Conflict
        API-->>Customer: 409 Conflict
    else new key
        PS->>PS: create Payment (status Initiated), save IdempotencyRecord
        PS->>FC: run(customer, amount)
        Note over FC: Chain: BlockedAccountRule, DailyLimitRule, VelocityRule, min/max limits
        FC-->>PS: CheckResult

        alt fraud check fails
            PS->>PS: transitionTo(Rejected, reason)
            PS->>AL: write audit record
            PS-->>API: Payment Rejected
            API-->>Customer: Rejected + clear reason
        else checks pass
            PS->>W: hold(total, paymentRef)
            alt available balance < total
                W-->>PS: insufficient funds
                PS->>PS: transitionTo(Rejected, "insufficient funds")
                PS-->>API: Payment Rejected
                API-->>Customer: Rejected (balance unchanged)
            else funds available
                W->>W: append LedgerEntry HOLD (availableDelta -total, heldDelta +total)
                W-->>PS: LedgerEntry
                PS->>AL: write audit record (hold)
                PS->>PS: transitionTo(FundsHeld)
                PS->>F: forBiller(biller)
                F-->>PS: BillerAdapter
                PS->>PS: transitionTo(SentToBiller)
                PS->>BA: pay(reference, amount)
                BA->>Biller: send payment (unique reference, 10 s timeout)

                alt Biller confirms
                    Biller-->>BA: paid
                    BA-->>PS: BillerResult success
                    PS->>PS: transitionTo(Completed)
                    PS->>W: charge(total, paymentRef)
                    W->>W: append LedgerEntry CHARGE (heldDelta -total)
                    PS->>W: credit(fee, FeeIncome) on PayLink fees wallet
                    opt payment made by an agent
                        PS->>W: credit(40% of fee, Commission) on agent wallet
                    end
                    PS->>AL: write audit records (charge, fee, commission)
                    PS->>N: send SMS + push (Completed)
                    PS-->>API: Payment Completed
                    API-->>Customer: Completed
                else Biller refuses
                    Biller-->>BA: refused (error code)
                    BA-->>PS: BillerResult failed
                    PS->>PS: transitionTo(Failed, reason)
                    Note over PS,W: Release and Refunded step: see sequence-refund-failed-payment.md
                    PS->>W: release(total, paymentRef)
                    PS->>PS: transitionTo(Refunded)
                    PS->>N: send SMS + push (Failed, clear reason)
                    PS-->>API: Payment Refunded
                    API-->>Customer: Failed, money returned
                else No answer within 10 seconds
                    BA-->>PS: timeout
                    PS->>PS: transitionTo(Unknown)
                    Note over PS,W: Money stays held. Never refunded automatically.
                    PS-->>API: Payment Unknown
                    API-->>Customer: "Being processed"
                    Note over PS,Biller: Re-queried after 1, 5, 15 min (retryUnknown), then waits for reconciliation
                end
            end
        end
    end
```
