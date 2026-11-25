# PayLink - Domain Class Diagram

Key design points: `Wallet` has no stored balance (available = sum of `availableDelta`, held = sum of `heldDelta` of its ledger entries); `LedgerEntry` and `AuditLog` are immutable; `PaymentStatus` has exactly the 8 states of section 2.5; a refund of a Completed payment is a separate `RefundRequest` (decision A-2). Patterns visible: Strategy (fees), Chain of Responsibility (fraud rules), Adapter and Factory (billers).

```mermaid
classDiagram
direction TB

%% ===================== Accounts and Wallet =====================
class User {
  <<abstract>>
  +UUID id
  +String name
  +String phone
  +String email
  +String passwordHash
  +AccountStatus status
  +DateTime blockedUntil
  +isBlocked(now) bool
  +block(until, reason) void
  +unblock() void
}
class Customer {
  +VerificationLevel level
  +upgradeToVerified() void
}
class Agent {
  +String terminalId
}
class Admin
class SupportEmployee

class Wallet {
  +UUID id
  +WalletType type
  +String currency
  +availableBalance() Decimal
  +heldBalance() Decimal
  +totalBalance() Decimal
  +hold(total, paymentRef) LedgerEntry
  +release(total, paymentRef) LedgerEntry
  +charge(total, paymentRef) LedgerEntry
  +credit(amount, type, ref) LedgerEntry
}
note for Wallet "No stored balance field.\navailable = SUM(availableDelta)\nheld = SUM(heldDelta)\nof its ledger entries.\nTotal = available + held."

class LedgerEntry {
  <<immutable>>
  +UUID id
  +LedgerEntryType type
  +Decimal amount
  +Decimal availableDelta
  +Decimal heldDelta
  +String reference
  +DateTime createdAt
}
note for LedgerEntry "Append-only. Never edited or deleted.\nCorrections are new entries."

class RefundRequest {
  +UUID id
  +RefundStatus status
  +String reason
  +DateTime decidedAt
  +approve(supportId) void
  +reject(supportId, reason) void
}

%% ===================== Biller Catalog =====================
class Biller {
  +UUID id
  +String name
  +BillerProtocol protocol
  +bool active
  +Decimal minAmount
  +Decimal maxAmount
  +enable() void
  +disable() void
}
class BillerService {
  +UUID id
  +String name
  +ServiceType serviceType
  +bool active
}
class RequiredField {
  +String name
  +String label
  +String dataType
}

%% ===================== Payment Processing =====================
class Payment {
  +UUID id
  +String reference
  +Decimal amount
  +Decimal fee
  +Decimal total
  +PaymentStatus status
  +String failureReason
  +int retryCount
  +DateTime nextRetryAt
  +DateTime createdAt
  +transitionTo(newStatus, reason) void
  +isFinal() bool
}
class PaymentStateChange {
  +PaymentStatus fromStatus
  +PaymentStatus toStatus
  +String reason
  +DateTime changedAt
}
class IdempotencyRecord {
  +String key
  +String requestHash
  +DateTime expiresAt
}
class PaymentService {
  +pay(request, idempotencyKey) Payment
  +retryUnknown(paymentId) void
  +handleCallback(callback) void
}

class PaymentStatus {
  <<enumeration>>
  Initiated
  FundsHeld
  SentToBiller
  Completed
  Failed
  Unknown
  Rejected
  Refunded
}

%% ===================== Fees and Commissions =====================
class FeeStrategy {
  <<interface>>
  +calculate(amount) Decimal
}
class FixedFee
class PercentageFee {
  +Decimal rate
  +Decimal minimum
}
class TieredFee
class Promotion {
  +Date startDate
  +Date endDate
  +isActive(today) bool
}
class FeeCalculator {
  +feeFor(biller, amount, today) Decimal
}
class CommissionPolicy {
  +Decimal rate
  +commissionFor(fee) Decimal
}

%% ===================== Fraud Checks (Chain of Responsibility) =====================
class FraudRule {
  <<interface>>
  +check(customer, amount) CheckResult
}
class BlockedAccountRule
class DailyLimitRule
class VelocityRule
class FraudChecker {
  +run(customer, amount) CheckResult
}

%% ===================== Biller Integration (Adapter + Factory) =====================
class BillerAdapter {
  <<interface>>
  +inquire(fields) BillInquiry
  +pay(reference, amount) BillerResult
  +queryStatus(reference) BillerResult
}
class ElectroCoAdapter
class AquaCoAdapter
class TopUpNetAdapter
class NetCoAdapter
class BillerAdapterFactory {
  +forBiller(biller) BillerAdapter
}
class BillerCallback {
  +String billerReference
  +String result
  +DateTime receivedAt
  +bool ignored
}

%% ===================== Notifications =====================
class Notification {
  +UUID id
  +Channel channel
  +NotificationStatus status
  +int attempts
  +DateTime nextRetryAt
  +markSent() void
  +markUndelivered() void
}

%% ===================== Reconciliation and Audit =====================
class SettlementFile {
  +Date businessDate
  +String fileName
}
class SettlementRecord {
  +String billerReference
  +Decimal amount
  +String billerStatus
}
class ReconciliationReport {
  +Date businessDate
}
class ReconciliationItem {
  +DifferenceType difference
  +bool flaggedForSupport
}
class AuditLog {
  <<immutable>>
  +UUID id
  +String action
  +String entityType
  +String oldValue
  +String newValue
  +Decimal amount
  +String reason
  +DateTime createdAt
}

class BillInquiry {
  +Decimal amount
  +Decimal fee
  +Decimal total
}
class SystemSetting {
  +String key
  +String value
  +DateTime updatedAt
  +change(newValue, adminId) void
}
class ReportingService {
  +dailyTotals(date) DailyTotals
}
class DailyTotals {
  +int paymentCount
  +Decimal paymentAmount
  +Decimal feesEarned
  +Decimal commissionsPaid
  +failuresPerBiller() Map
}

%% ===================== Enumerations =====================
class AccountStatus {
  <<enumeration>>
  Active
  Blocked
}
class VerificationLevel {
  <<enumeration>>
  Basic
  Verified
}
class WalletType {
  <<enumeration>>
  Customer
  Agent
  PayLinkFees
}
class LedgerEntryType {
  <<enumeration>>
  Topup
  Hold
  Release
  Charge
  FeeIncome
  Commission
  Refund
  CommissionReversal
}
class RefundStatus {
  <<enumeration>>
  Pending
  Approved
  Rejected
}
class BillerProtocol {
  <<enumeration>>
  RestJson
  SoapXml
  AsyncJson
  BatchCsv
}

%% ===================== Relationships =====================
User <|-- Customer
User <|-- Agent
User <|-- Admin
User <|-- SupportEmployee

User "1" --> "0..1" Wallet : owns
Wallet "1" *-- "0..*" LedgerEntry : records

Customer "1" --> "0..*" Payment : makes
Agent "0..1" --> "0..*" Payment : pays on behalf of customer
Payment "*" --> "1" BillerService : pays for
Biller "1" *-- "1..*" BillerService : offers
BillerService "1" *-- "0..*" RequiredField : requires
Payment "1" *-- "0..*" PaymentStateChange : history
Payment "1" --> "1" PaymentStatus
Payment "0..1" -- "1" IdempotencyRecord : guarded by
Payment "1" --> "0..*" LedgerEntry : generates
Payment "1" --> "0..*" Notification : triggers
Payment "1" --> "0..*" BillerCallback : receives
Payment "1" --> "0..*" RefundRequest : may have
RefundRequest "*" --> "1" Customer : requested by
RefundRequest "*" --> "0..1" SupportEmployee : decided by

PaymentService ..> FraudChecker : uses
PaymentService ..> FeeCalculator : uses
PaymentService ..> BillerAdapterFactory : uses
PaymentService ..> Wallet : hold / release / charge
PaymentService ..> Payment : creates and moves

FeeStrategy <|.. FixedFee
FeeStrategy <|.. PercentageFee
FeeStrategy <|.. TieredFee
FeeCalculator ..> FeeStrategy
FeeCalculator ..> Promotion
Biller "1" --> "0..*" Promotion : may have
Biller "1" --> "1" FeeStrategy : priced by
Agent ..> CommissionPolicy : earns via

FraudRule <|.. BlockedAccountRule
FraudRule <|.. DailyLimitRule
FraudRule <|.. VelocityRule
FraudChecker o-- "1..*" FraudRule : chain

BillerAdapter <|.. ElectroCoAdapter
BillerAdapter <|.. AquaCoAdapter
BillerAdapter <|.. TopUpNetAdapter
BillerAdapter <|.. NetCoAdapter
BillerAdapterFactory ..> BillerAdapter : creates
Biller "1" --> "1" BillerProtocol

Customer "1" --> "0..*" Notification : receives
SettlementFile "1" *-- "0..*" SettlementRecord
SettlementFile "1" --> "0..1" ReconciliationReport
ReconciliationReport "1" *-- "0..*" ReconciliationItem
ReconciliationItem "*" --> "0..1" Payment
Biller "1" --> "0..*" SettlementFile
User "1" --> "0..*" AuditLog : actor of

BillerAdapter ..> BillInquiry : returns
PaymentService ..> SystemSetting : reads limits and rates
User "1" --> "0..*" SystemSetting : updates
ReportingService ..> DailyTotals : builds
ReportingService ..> Payment : aggregates
```