# PayLink — Phase 1 Requirements

**Declared Tech Stack (Phase 1):** FastAPI + PostgreSQL + Alembic + pytest + ruff

---

## 1. Problem Summary

PayLink is a backend for a digital wallet in Egypt. Customers fund a wallet and use it to pay utility bills (electricity, water, mobile top-up, internet) in the app or through an agent. PayLink charges a fee per payment and pays agents a commission.

Because PayLink holds customers' money, it must never double-charge, charge for a payment the biller did not receive, or lose track of funds. Every money movement is recorded, funds are held before the biller is called, and failures (timeouts, refusals, duplicates, late callbacks) are handled without guessing. Billers use different protocols, and adding a new one must be cheap.

---

## 2. Stakeholders

| Stakeholder | Needs |
| :--- | :--- |
| Customer | Register, top up, view balances and history, inquire and pay bills, get clear results and notifications |
| Agent | Pay bills on behalf of customers and earn commission |
| Admin | Manage billers, services, fees and limits |
| Support employee | Find a payment by reference, see its full history, block or unblock accounts |
| Biller (ElectroCo, AquaCo, TopUpNet, NetCo) | Receive each payment exactly once, with a unique reference, and get settled correctly |
| PayLink management | Correct money, low fraud, an audit trail, fast onboarding of new billers |
| Regulators | Traceable, auditable handling of customer funds |

---

## 3. User Stories (FR-1 to FR-28)

All amounts are exact decimals in EGP. Limits and fees come from configuration.

### FR-1: Register
**Priority:** Must  
*As a customer, I want to register so that I get a wallet with a basic verification level.*
* **Given** valid name, phone number, email and password, **when** I register, **then** an account and a wallet with 0.00 EGP are created and my level is Basic.
* **Given** a phone number already registered, **when** I register with it, **then** registration is rejected with a "phone already in use" error and no account is created.

### FR-2: Upgrade to Verified
**Priority:** Should  
*As a customer, I want to be verified so that I get higher limits.*
* **Given** a Basic customer, **when** an admin marks the customer Verified, **then** the level is Verified and the daily limit changes from 5,000 to 30,000 EGP.
* **Given** a Verified customer who pays 6,000 EGP in one day, **when** the daily limit is checked, **then** the payment is allowed.

### FR-3: View balance and history
**Priority:** Must  
*As a customer, I want to see my balances and history so that I can track my money.*
* **Given** a wallet with 1,000 EGP available and 352.50 EGP held, **when** I request my balance, **then** I see available 1,000.00 and held 352.50.
* **Given** past transactions, **when** I request history, **then** I see them newest first, each with date, type, amount, reference and status.
* **Given** another customer's wallet, **when** I request it, **then** access is denied.

### FR-4: Top up
**Priority:** Must  
*As a customer, I want to top up by simulated card or agent cash so that I can fund payments.*
* **Given** a wallet with 100.00 EGP, **when** a 200.00 EGP card top-up succeeds, **then** available balance is 300.00 and a ledger entry of type TOPUP for +200.00 exists.
* **Given** a card top-up that is declined, **when** the result arrives, **then** the balance is unchanged and no ledger entry is created.
* **Given** a top-up amount of 0 or less, **when** I submit it, **then** it is rejected.

### FR-5: Ledger
**Priority:** Must  
*As the system, I want every balance change recorded as a ledger entry so that balances can always be recomputed and audited.*
* **Given** any hold, release, charge, top-up, fee or refund, **when** it happens, **then** a ledger entry is created with wallet, type, amount, reference and timestamp.
* **Given** a wallet, **when** its balance is calculated, **then** available equals the sum of its available-side ledger entries, and no code overwrites a balance directly.
* **Given** a ledger entry, **when** anyone tries to edit or delete it, **then** the operation is refused; corrections are new entries.

### FR-6: Manage billers and services
**Priority:** Must  
*As an admin, I want to add, edit and disable billers and services so that the catalog stays current.*
* **Given** I am an admin, **when** I add a biller with name, service type, required fields and min/max amounts, **then** it appears in the catalog as active.
* **Given** an existing biller, **when** I edit its minimum amount, **then** new inquiries use the new value.
* **Given** an active biller, **when** I disable it, **then** it no longer appears for customers and payments to it are rejected with "biller unavailable".
* **Given** I am not an admin, **when** I try any of these actions, **then** I get 403 Forbidden.

### FR-7: View billers and required fields
**Priority:** Must  
*As a customer, I want to see billers and what each needs so that I know what to enter.*
* **Given** active billers, **when** I list billers, **then** I see only active ones.
* **Given** I select ElectroCo, **when** I view its details, **then** I see "meter number" as a required field; for TopUpNet, "phone number".

### FR-8: Bill inquiry
**Priority:** Must  
*As a customer, I want to see amount, fee and total before paying.*
* **Given** a valid meter number with 350.00 EGP due, **when** I run an inquiry, **then** I see amount 350.00, fee 2.50, total 352.50 EGP.
* **Given** a biller with an active promotion, **when** I inquire, **then** the fee shown is 0.00 and the total equals the amount.
* **Given** the biller returns an error or does not answer within 10 seconds, **when** I inquire, **then** I get a clear failure message and cannot proceed to payment.
* **Given** a missing required field, **when** I inquire, **then** the request is rejected with a validation error.

### FR-9: Pay a bill
**Priority:** Must  
*As a customer, I want to pay a bill from my wallet.*
* **Given** an inquiry total of 352.50 and available balance of 1,000.00, **when** I pay and ElectroCo confirms, **then** the payment is Completed, available balance is 647.50, held is 0, and ledger entries exist for the hold, the charge and the 2.50 fee income.
* **Given** available balance of 300.00 and a total of 352.50, **when** I pay, **then** the payment is Rejected for insufficient funds, no biller call is made, and the balance is unchanged.
* **Given** an amount below 5 or above 10,000 EGP, **when** I pay, **then** it is rejected with a limit message.
* **Given** a payment of 400.00 would take a Basic customer's day above 5,000 EGP, **when** I pay, **then** it is Rejected with a "daily limit" reason.

### FR-10: Idempotency
**Priority:** Must  
*As a customer, I want a repeated request to return the first result so that a slow network never charges me twice.*
* **Given** a payment sent with key K that was processed, **when** the same request with key K arrives again, **then** the original result is returned and no new payment or ledger entry is created.
* **Given** two requests with key K arriving at the same moment, **when** both are processed, **then** exactly one payment exists.
* **Given** key K reused with a different amount or bill, **when** it arrives, **then** it is rejected with 409 Conflict and the original payment is unaffected.

### FR-11: Payment life cycle
**Priority:** Must  
*As the system, I want payments to follow only the allowed transitions of §2.5 so that states stay trustworthy.*
* **Given** a payment in Initiated, **when** fraud checks pass and funds suffice, **then** it moves to FundsHeld; when they fail, it moves to Rejected.
* **Given** a payment in SentToBiller, **when** the biller confirms, **then** it becomes Completed; refuses, Failed; no answer in 10 seconds, Unknown.
* **Given** a payment in Completed, **when** a "biller refuses" event arrives, **then** the transition is rejected, the state stays Completed and the attempt is logged.
* **Given** a payment in Failed, **when** the hold is released, **then** it becomes Refunded; Completed, Rejected and Refunded accept no further transitions.

### FR-12: Hold and release funds
**Priority:** Must  
*As the system, I want funds held before the biller is called so that money is protected.*
* **Given** a total of 352.50, **when** the payment reaches FundsHeld, **then** available decreases by 352.50, held increases by 352.50, and the biller has not yet been called.
* **Given** AquaCo refuses with an error code, **when** the payment becomes Failed, **then** the 352.50 is released to available, the payment becomes Refunded, and the customer gets an SMS with a clear reason.
* **Given** two simultaneous payments and a balance covering only one, **when** both run, **then** one succeeds, the other is Rejected, and the balance never goes below 0.

### FR-13: Timeout and retry
**Priority:** Must  
*As a customer, I want a slow biller handled safely so that I am neither charged wrongly nor refunded wrongly.*
* **Given** ElectroCo answers after 12 seconds, **when** the 10-second timeout passes, **then** the payment becomes Unknown, I am told it is being processed, and the money stays held.
* **Given** a payment in Unknown, **when** 1, 5 and 15 minutes pass without an answer, **then** the system re-queries the biller at each point (3 retries) and then waits for reconciliation.
* **Given** a re-query shows the biller confirmed, **when** it arrives, **then** the payment becomes Completed; if the biller refused or reconciliation finds no payment, it becomes Failed and the hold is released.
* **Given** a payment in Unknown, **when** no confirmation exists yet, **then** it is never refunded automatically.

### US-14 (FR-14): Receive TopUpNet callbacks
**Priority:** Must  
*As a system operator, I want the system to accept asynchronous callbacks from TopUpNet and ignore duplicates, so that a mobile top-up is completed exactly once.*
* **Given** TopUpNet has replied "accepted" to a top-up request, **when** the callback has not arrived yet, **then** the payment stays in the SentToBiller state, and becomes Unknown if no answer comes within the timeout.
* **Given** a top-up payment is in the SentToBiller or Unknown state, **when** TopUpNet calls the callback URL with "success", **then** the payment becomes Completed once.
* **Given** a payment is already Completed, **when** TopUpNet sends the same "success" callback again, **then** the second callback is ignored and logged, and the payment is not changed.
* **Given** a payment is in the Unknown state, **when** TopUpNet calls the callback with "failed", **then** the payment becomes Failed, and then Refunded once the hold is released to the wallet.
* **Given** a payment is already Failed or Refunded, **when** TopUpNet sends a "success" callback, **then** the callback is ignored and logged, and the case is flagged for support.

### US-15 (FR-15): Support at least three billers
**Priority:** Must  
*As a customer, I want to pay bills to ElectroCo, AquaCo and TopUpNet, so that I can pay my electricity, water and mobile top-up from one wallet.*
* **Given** a customer has enough funds, **when** they pay an ElectroCo bill (REST, JSON), **then** the payment becomes Completed immediately after the biller confirms.
* **Given** a customer has enough funds, **when** they pay an AquaCo bill (XML over HTTP, 2 to 4 seconds), **then** the payment becomes Completed after the biller confirms, and is rejected by the biller if the amount is above the bill amount.
* **Given** a customer has enough funds, **when** they pay a TopUpNet top-up (asynchronous JSON), **then** the biller first replies "accepted" and the payment becomes Completed or Failed only when the callback arrives.
* **Given** one biller is down, **when** a customer pays another biller, **then** that payment is not affected.

### US-16 (FR-16): Calculate fees correctly
**Priority:** Must  
*As a customer, I want to see the correct service fee before I pay, so that I know the exact total.*
* **Given** an electricity or water bill, **when** the fee is calculated, **then** the fee is a fixed 2.50 EGP.
* **Given** a mobile top-up of 100.00 EGP, **when** the fee is calculated, **then** the fee is 1.50 EGP (1.5%, minimum 1 EGP).
* **Given** an internet bill of 200.00 EGP or less, **when** the fee is calculated, **then** the fee is 2 EGP, and 4 EGP for amounts above 200 EGP.
* **Given** a promotion period is active for one chosen biller, **when** a payment is made to that biller, **then** the fee is 0.

### US-17 (FR-17): Agent pays on behalf of a customer
**Priority:** Should  
*As an agent, I want to pay a bill on behalf of a customer at my terminal and earn a commission, so that I am rewarded for serving customers.*
* **Given** an agent pays a bill for a customer, **when** the payment is created, **then** the customer's wallet is charged the amount plus the service fee, and the agent's wallet is not charged.
* **Given** an agent pays a bill for a customer and the payment completes, **when** the payment reaches the Completed state, **then** 40% of the service fee is credited to the agent's wallet (for example, 1.00 EGP on a 2.50 EGP fee).
* **Given** an agent pays a bill for a customer and the payment fails, **when** the payment reaches the Failed state, **then** no commission is credited to the agent.

### US-18 (FR-18): Reject payments above the limits
**Priority:** Must  
*As a customer, I want to be told clearly when my payment is above the allowed limits, so that I understand why it was rejected.*
* **Given** a payment amount above 10,000 EGP or below 5 EGP, **when** the customer tries to pay, **then** the payment is Rejected with a clear reason about the single-payment limit.
* **Given** a basic account that has already paid 4,900 EGP today, **when** the customer tries to pay 200 EGP, **then** the payment is Rejected with a clear reason about the daily limit (5,000 EGP for basic, 30,000 EGP for verified).
* **Given** a customer has payments today that are Completed or have money held (FundsHeld, SentToBiller, Unknown), **when** the daily limit is checked, **then** all of these payments are counted.
* **Given** a payment of 100.00 EGP with a service fee of 2.50 EGP, **when** the daily limit is checked, **then** only the 100.00 EGP is counted, not the fee.
* **Given** a rejected payment, **when** the rejection happens, **then** no money is held from the wallet.

### US-19 (FR-19): Block an account after too many payments
**Priority:** Should  
*As a support employee, I want the system to block an account that makes more than 5 payments in 60 seconds, so that fraud and abuse are limited.*
* **Given** an account has made 5 payments in the last 60 seconds, **when** it makes a 6th payment, **then** the payment is Rejected and the account is blocked for 10 minutes.
* **Given** an account is blocked by the velocity rule, **when** 10 minutes have passed, **then** the account can make payments again.

### US-20 (FR-20): Search a payment by reference
**Priority:** Must  
*As a support employee, I want to search for a payment by its reference and see its full history, so that I can help customers who complain about a payment.*
* **Given** a payment exists with a known reference, **when** support searches by that reference, **then** the system shows the payment, its current state, and every state change with date and time.
* **Given** no payment exists with the reference entered, **when** support searches by it, **then** the system shows a clear "not found" message.

### US-21 (FR-21): Block and unblock an account
**Priority:** Should  
*As a support employee, I want to block and unblock a customer account, so that I can stop suspicious activity and restore normal access.*
* **Given** an active account, **when** support blocks it, **then** every new payment from that account is Rejected with a clear reason, and the action is written to the audit log.
* **Given** a blocked account, **when** support unblocks it, **then** the account can make payments again, and the action is written to the audit log.

### US-22 (FR-22): Notify the customer on completion and failure
**Priority:** Must  
*As a customer, I want to receive an SMS and a push message when my payment completes or fails, so that I know the result without checking the app.*
* **Given** a payment reaches the Completed state, **when** the notification is sent, **then** the customer receives an SMS and a push message confirming the payment.
* **Given** a payment reaches the Failed state, **when** the notification is sent, **then** the customer receives an SMS and a push message with a clear reason for the failure.
* **Given** the SMS provider is down when a payment completes, **when** the notification fails, **then** the payment still stays Completed.

### US-23 (FR-23): Retry failed notifications
**Priority:** Should  
*As a customer, I want the system to retry a failed SMS or email, so that I still get my message when a provider has a temporary problem.*
* **Given** an SMS or email fails to send, **when** the failure is detected, **then** the system retries sending up to 3 times, after 1, 5 and 15 minutes (values set in configuration).
* **Given** all 3 retries have failed, **when** the last retry fails, **then** the notification is marked undelivered and the payment state is not changed.
* **Given** a retry succeeds, **when** the message is delivered, **then** no further retries are made.

### US-24 (FR-24): Edit fees and limits without redeploying
**Priority:** Should  
*As an admin, I want to edit fee and limit values without redeploying the system, so that business rule changes take effect quickly and safely.*
* **Given** an admin changes a value such as the basic daily limit from 5,000 EGP to 6,000 EGP, **when** the change is saved, **then** new payments use the new value without a redeploy or restart, and payments already in progress are not affected.
* **Given** an admin enters an invalid value (for example, a negative fee), **when** they try to save it, **then** the system rejects the change with a clear message.
* **Given** an admin changes a fee or limit value, **when** the change is saved, **then** the change is written to the audit log.

### US-25 (FR-25): Write an audit log for money movements and admin actions
**Priority:** Must  
*As a compliance officer, I want every money movement and admin action recorded in an audit log, so that we can always see who did what, when and why.*
* **Given** any money movement (hold, charge, release, refund, top-up, commission), **when** it happens, **then** an audit record is written with who, when, why, and the amount.
* **Given** an admin adds, edits or disables a biller or changes a fee or limit, **when** the action is done, **then** an audit record is written with the admin's identity and the old and new values.
* **Given** an audit record exists, **when** anyone tries to edit or delete it, **then** the system does not allow it.

### US-26 (FR-26): Daily reconciliation report
**Priority:** Should  
*As a support employee, I want the system to compare its payments with the biller's settlement file every night and produce a report, so that I can find and investigate differences.*
* **Given** a settlement file from a biller is received, **when** the nightly reconciliation runs, **then** the system compares every payment in the file with PayLink's own records and produces a daily report.
* **Given** the settlement file lists a payment that PayLink has as Failed, **when** the report is produced, **then** the difference is flagged for support to review.
* **Given** a payment is in the Unknown state, its 3 retries (after 1, 5 and 15 minutes) have finished, and the settlement file has no record of it, **when** the report is produced, **then** the payment becomes Failed, and then Refunded once the hold is released to the wallet.

### US-27 (FR-27): Request a refund of a completed payment
**Priority:** Could  
*As a customer, I want to request a refund of a completed payment, so that I can get my money back if the payment was made by mistake.*
* **Given** a payment is Completed, **when** the customer requests a refund, **then** a refund request is created with status Pending and waits for support approval, and the payment stays Completed.
* **Given** support approves the refund request, **when** the approval is saved, **then** the customer receives the full amount including the service fee through a new ledger entry, the payment state does not change, and the action is written to the audit log.
* **Given** the refunded payment was made by an agent, **when** support approves the refund, **then** the agent commission is reversed with a new ledger entry.
* **Given** support rejects the refund request, **when** the rejection is saved, **then** the wallet is not changed and the customer is told the reason.
* **Given** a payment is Failed, Rejected or Unknown, **when** the customer requests a refund, **then** the request is refused with a clear reason: a Failed payment is refunded automatically when the hold is released, an Unknown payment is never refunded until the system is sure the biller did not receive it, and a Rejected payment never had money held.

### US-28 (FR-28): View daily totals
**Priority:** Could  
*As an admin, I want to view daily totals of payments, fees earned, commissions paid and failures per biller, so that I can follow the business and spot problems.*
* **Given** payments were made during a day, **when** the admin opens the daily totals, **then** the system shows the number and amount of payments, total fees earned, and total commissions paid for that day.
* **Given** some payments failed during the day, **when** the admin opens the daily totals, **then** the system shows the number of failures for each biller.

---

## 4. Non-Functional Requirements (NFR-1 to NFR-6)

### NFR-1: Correctness
* **Priority:** Must
* **Requirement:** The system must never charge a customer twice for the same payment and must never allow a negative wallet balance.
* **Measure:** In the duplicate-request test and the concurrency test, double charges = 0 and negative balances = 0.

### NFR-2: Performance
* **Priority:** Must
* **Requirement:** The system must handle a high payment load against the mock billers.
* **Measure:** 100 payments per second sustained for 1 minute, with the load test report attached.

### NFR-3: Resilience
* **Priority:** Must
* **Requirement:** A failure or outage of one biller must not stop payments to the other billers.
* **Measure:** With ElectroCo mock set to fail, payments to AquaCo and TopUpNet still complete successfully (100% of test payments).

### NFR-4: Modifiability
* **Priority:** Must
* **Requirement:** Adding a new biller must only require a new integration and configuration, with no changes to existing modules.
* **Measure:** When a new biller is added, the number of files changed outside the Biller Integration module and configuration = 0.

### NFR-5: Auditability
* **Priority:** Must
* **Requirement:** Every money movement and admin action must be recorded in an audit log with who, when and why.
* **Measure:** 100% of ledger entries and admin actions have a matching audit record, checked by an automated test.

### NFR-6: Testability
* **Priority:** Must
* **Requirement:** The domain logic must be covered by automated tests, and coverage must be reported by the pipeline.
* **Measure:** At least 70% line coverage on domain logic, shown in the CI report on every push.

---

## 5. Priority Summary

| Priority | Requirements |
| :--- | :--- |
| Must | FR-1, FR-3, FR-4, FR-5, FR-6, FR-7, FR-8, FR-9, FR-10, FR-11, FR-12, FR-13, US-14 (FR-14), US-15 (FR-15), US-16 (FR-16), US-18 (FR-18), US-20 (FR-20), US-22 (FR-22), US-25 (FR-25), NFR-1, NFR-2, NFR-3, NFR-4, NFR-5, NFR-6 |
| Should | FR-2, US-17 (FR-17), US-19 (FR-19), US-21 (FR-21), US-23 (FR-23), US-24 (FR-24), US-26 (FR-26) |
| Could | US-27 (FR-27), US-28 (FR-28) |

---

## 6. Ambiguities and Decisions

| # | Ambiguity in the brief | Decision |
| :--- | :--- | :--- |
| 1 | What "verification" means? | Simulated: an admin marks a customer Verified. No document upload. |
| 2 | What counts toward the daily limit? | Bill amounts of payments in FundsHeld, SentToBiller, Unknown or Completed. Failed, Refunded and Rejected do not count. |
| 3 | Do fees count toward the daily limit and the 10,000 max? | No. Limits apply to the bill amount; the wallet must still cover amount plus fee. |
| 4 | Do top-ups face limits? | Payment limits do not apply to top-ups; only amount > 0 is checked. |
| 5 | What happens when the Same idempotency key is sent with a different request? | Return 409 Conflict; the original is unchanged. |
| 6 | What are the Scope and lifetime of idempotency keys? | Unique per customer and key, kept 24 hours (configurable). |
| 7 | Can a Payment be made when the inquiry fails? | Not allowed for live billers. NetCo (optional, no live inquiry) is out of scope unless implemented. |
| 8 | How is a Promotion fee displayed? | The inquiry already shows the promotional fee (0.00). |
| 9 | Which fields are required at Registration? | Name, phone (unique), email, password. |
| 10 | Which fields does the Transaction history show? | Date, type, amount, reference, status. |
| 11 | Is held money counted in the balance? | Available and held are shown separately; total = available + held. |
| 12 | The brief says "more than 5 payments in 60 seconds is blocked". Is the 6th payment rejected, or is the account blocked only after it? (US-19 (velocity rule)) | The 6th payment is Rejected and the account is blocked for 10 minutes. ("More than 5" means the 6th is the first one over the limit, so it must not go through) |
| 13 | Section 2.5 says Completed is final and Refunded only comes after Failed. How can a customer get a refund of a Completed payment (FR-27)? (US-27 (refund)) | A refund of a Completed payment is a separate refund request with its own ledger entry. The payment stays Completed. (It keeps the lifecycle table intact and keeps the ledger as the only source of balances) |
| 14 | When a completed payment is refunded, is the service fee refunded too? And is the agent commission taken back? (US-27 (refund)) | The customer is refunded the full amount including the fee, and the agent commission is reversed with a new ledger entry. (A refund because of a mistake should leave the customer and PayLink as if the payment never happened, and the ledger keeps every step visible) |
| 15 | What happens if TopUpNet sends "success" for a payment that is already Failed or Refunded? (US-14 (callbacks)) | The callback is ignored and logged, and the case is flagged for support in the reconciliation report. (Failed and Refunded are not allowed to change back, and money must not be moved twice) |
| 16 | The brief says TopUpNet answers "accepted" first. Which state is the payment in while waiting for the callback? (US-14 (callbacks)) | SentToBiller, and it becomes Unknown if no answer comes within the timeout. (It is the only state in section 2.5 that fits, so no new state is added) |
| 17 | Who pays the service fee when an agent pays for a customer, and whose wallet is charged? (US-17 (agent)) | The customer's wallet is charged the amount plus fee. The agent only earns 40% of the fee. (The brief says the commission is credited to the agent, not that the agent pays) |
| 18 | Does the daily limit count only Completed payments, or also payments that are held or Unknown? (US-18 (limits)) | Count Completed payments plus payments with money held (FundsHeld, SentToBiller, Unknown). (Otherwise a customer could exceed the limit with several payments in progress) |
| 19 | Is the daily limit calculated on the amount only, or on amount plus fee? (US-18 (limits)) | Amount only. (The brief calls it a "payment limit" and the fee is PayLink's charge) |
| 20 | What happens to payments already in progress when support blocks an account? (US-21 (block)) | They continue normally. The block applies only to new payments. (Stopping a payment already sent to a biller could cause an inconsistency) |
| 21 | How long should the system wait between the 3 notification retries? The brief gives the number of retries but not the delay (US-23 (notification retries)) | Retries happen after 1, 5 and 15 minutes, set in configuration. (It reuses the delays of the biller retries and keeps values out of code) |
| 22 | When does an Unknown payment that is missing from the settlement file become Failed? (US-26 (reconciliation)) | After the 3 retries (1, 5 and 15 minutes) have finished, at the next reconciliation run. (Section 2.6 says the payment is re-queried 3 times before it waits for reconciliation) |
| 23 | Do changes to fees and limits affect payments already in progress? (US-24 (config)) | No, only new payments. (The customer must pay the fee that was shown to them in the inquiry) |