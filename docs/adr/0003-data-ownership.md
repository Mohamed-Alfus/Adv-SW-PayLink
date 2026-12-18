# ADR 0003: Who owns which data

> Draft by Module A (Ahad). Check the number with the team: if 0003 is already used, rename it.

## Status

Proposed.

## Context

PayLink is a modular monolith. Six modules need data. Money must stay correct, so we must be
clear about who is allowed to write each table. If two modules write the same table, a bug in one
can break money in the other.

## Options

**Option A: every module owns its tables and others only call its public interface.**
Good: one writer per table, easy to audit, the module can later become a service.
Bad: more code (calls instead of joins), and some reads need an extra call.

**Option B: one shared database and every module reads and writes any table.**
Good: fast to write, simple queries and joins.
Bad: no clear owner, a change in a table can break other modules, and the audit trail of money
cannot be trusted.

## Decision

Option A. The owners are:

| Module | Owns (writes) | Others may |
|---|---|---|
| Accounts and Wallet (A) | `users`, `wallets`, `ledger_entries`, `refund_requests`, `audit_logs`, `system_settings` | call `Wallet.hold/release/charge/top_up`, read balances through the interface |
| Biller Catalog (A) | `billers`, `biller_services`, `service_required_fields` | read active billers through `BillerCatalog` |
| Fees and Commissions (A) | `fee_rules`, `promotions` | call `FeeCalculator.quote` |
| Payment Processing (B) | `payments`, `payment_state_history`, `idempotency_keys` | read a payment by reference |
| Biller Integration (C) | `biller_callbacks` | call the adapters |
| Notifications and Reconciliation (D) | `notifications`, `settlement_files`, `settlement_records`, `reconciliation_*` | listen to payment events |

Rules that follow:

1. Only the Wallet writes `ledger_entries`, and only by appending. A balance is always the sum of
   the entries.
2. Only `AuditLog.record` writes `audit_logs`. Every module calls it for money movements.
3. Payment Processing never changes a balance directly. It calls the Wallet.
4. A module that needs data from another module uses its public interface, never its tables.

## Consequences

- Good: one place to look when a balance is wrong, and each module can be tested alone.
- Bad: reading data from another module needs an interface call.
- Risk: today the services keep data in memory. When we move to PostgreSQL the same ownership
  applies, and the Wallet must use row locking (`SELECT ... FOR UPDATE`) for hard case 4.
