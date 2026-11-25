# PayLink - Use-Case Diagram

Mermaid has no native use-case diagram type, so this is a flowchart: yellow boxes are actors, rounded shapes are use cases, grey boxes are external systems. Dotted arrows marked `include` are steps that are always part of paying a bill; arrows marked `extend` are optional or conditional behaviour added to it. Payment states used in all diagrams: Initiated, FundsHeld, SentToBiller, Completed, Failed, Unknown, Rejected, Refunded.

```mermaid
flowchart LR
    Admin["Admin"]:::actor
    Support["Support Employee"]:::actor
    Customer["Customer"]:::actor
    Agent["Agent"]:::actor

    subgraph SYS["PayLink System"]
        subgraph BACK["Admin and Support functions"]
            A1(["Manage billers and services FR-6"])
            A2(["Mark customer Verified FR-2"])
            A3(["Edit fees and limits FR-24"])
            A4(["View daily totals FR-28"])
            S1(["Search payment by reference FR-20"])
            S2(["Block or unblock account FR-21"])
            S3(["Approve or reject refund FR-27"])
            S4(["View reconciliation report FR-26"])
        end

        subgraph CUST["Customer and Agent functions"]
            C1(["Register FR-1"])
            C2(["View balance and history FR-3"])
            C3(["Top up wallet FR-4"])
            C4(["View billers and fields FR-7"])
            C7(["Request refund FR-27"])
            C8(["Pay on behalf of customer FR-17"])
            C6(["Pay a bill FR-9 to FR-13"]):::main
        end

        subgraph STEPS["Steps always included in Pay a bill"]
            I1(["Run bill inquiry FR-8"])
            I2(["Check idempotency key FR-10"])
            I3(["Calculate fee FR-16"])
            I4(["Run fraud checks FR-18, FR-19"])
            I5(["Hold and release funds FR-12"])
            I6(["Call biller"])
            I7(["Send SMS and push FR-22"])
            I8(["Record ledger entry FR-5"])
            I9(["Write audit log FR-25"])
        end

        subgraph AUTO["Automatic functions"]
            B1(["Receive TopUpNet callback FR-14"])
            B2(["Retry Unknown payment FR-13"])
            B3(["Run nightly reconciliation FR-26"])
            B5(["Retry failed notification FR-23"])
        end

    end

    Biller["Biller: ElectroCo, AquaCo, TopUpNet, NetCo"]:::external
    Provider["SMS, Email and Push Provider"]:::external

    A1 & A2 & A3 & A4 --- Admin
    S1 & S2 & S3 & S4 --- Support
    Customer --- C1 & C2 & C3 & C4 & C6 & C7
    Agent --- C8 & C3 & C2

    C6 -.->|include| I1 & I2 & I3 & I4 & I5 & I6 & I7
    I5 -.->|include| I8
    I8 -.->|include| I9
    C8 -.->|extend| C6
    B1 -.->|extend| C6
    B2 -.->|extend| C6
    B5 -.->|extend| I7

    I6 --- Biller
    B1 --- Biller
    B3 --- Biller
    I7 --- Provider
    B5 --- Provider

    classDef actor fill:#fff3cd,stroke:#b8860b,color:#000
    classDef external fill:#e2e3e5,stroke:#555,color:#000
    classDef main fill:#d1e7dd,stroke:#0f5132,color:#000
```