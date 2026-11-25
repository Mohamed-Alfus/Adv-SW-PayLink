# PayLink - State Diagram: Payment life cycle

Exactly the table of section 2.5 of the brief. Completed, Rejected and Refunded are final.
Any other transition is refused, logged, and leaves the state unchanged (FR-11).

```mermaid
stateDiagram-v2
    [*] --> Initiated : payment created

    Initiated --> FundsHeld : fraud checks pass and wallet has enough funds
    Initiated --> Rejected : fraud check fails or insufficient funds

    FundsHeld --> SentToBiller : request sent to biller

    SentToBiller --> Completed : biller confirms
    SentToBiller --> Failed : biller refuses
    SentToBiller --> Unknown : no answer within 10 s

    Unknown --> Completed : biller later confirms (callback, retry, settlement file)
    Unknown --> Failed : biller later refuses, or reconciliation finds no payment

    Failed --> Refunded : hold released to wallet

    Completed --> [*]
    Rejected --> [*]
    Refunded --> [*]

    note right of Unknown
        Never refunded automatically.
        Money stays held. Re-queried after 1, 5, 15 min.
    end note
    note right of Completed
        A later refund (FR-27) is a separate RefundRequest.
        The payment stays Completed.
    end note
```
