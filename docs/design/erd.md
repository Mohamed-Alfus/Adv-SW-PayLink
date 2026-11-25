# PayLink - ER Diagram (PostgreSQL)

19 tables. Money columns are `NUMERIC(14,2)`. `ledger_entries` stores `available_delta` and `held_delta`, so balances are always computed. `idempotency_keys` is unique on (`customer_id`, `idem_key`). `ledger_entries` and `audit_logs` are append-only.

```mermaid
erDiagram
    USERS {
        uuid id PK
        varchar name
        varchar phone UK
        varchar email UK
        varchar password_hash
        varchar role "CUSTOMER, AGENT, ADMIN, SUPPORT"
        varchar verification_level "BASIC, VERIFIED (customers)"
        varchar status "ACTIVE, BLOCKED"
        timestamp blocked_until "velocity or support block"
        varchar terminal_id "agents only"
        timestamp created_at
    }

    WALLETS {
        uuid id PK
        uuid owner_id FK "null for PAYLINK_FEES wallet"
        varchar wallet_type "CUSTOMER, AGENT, PAYLINK_FEES"
        varchar currency "EGP"
        timestamp created_at
    }

    LEDGER_ENTRIES {
        uuid id PK
        uuid wallet_id FK
        uuid payment_id FK "nullable (top-ups)"
        varchar entry_type "TOPUP, HOLD, RELEASE, CHARGE, FEE_INCOME, COMMISSION, REFUND, COMMISSION_REVERSAL"
        numeric amount "NUMERIC(14,2) always positive"
        numeric available_delta "NUMERIC(14,2)"
        numeric held_delta "NUMERIC(14,2)"
        varchar reference
        timestamp created_at
    }

    BILLERS {
        uuid id PK
        varchar name UK
        varchar protocol "REST_JSON, SOAP_XML, ASYNC_JSON, BATCH_CSV"
        boolean active
        numeric min_amount
        numeric max_amount
        timestamp created_at
    }

    BILLER_SERVICES {
        uuid id PK
        uuid biller_id FK
        varchar name
        varchar service_type "ELECTRICITY, WATER, MOBILE, INTERNET"
        boolean active
    }

    SERVICE_REQUIRED_FIELDS {
        uuid id PK
        uuid service_id FK
        varchar field_name "meter_number, phone_number"
        varchar label
        varchar data_type
        boolean required
    }

    FEE_RULES {
        uuid id PK
        uuid biller_id FK
        varchar fee_type "FIXED, PERCENTAGE, TIERED"
        numeric fixed_amount
        numeric percentage
        numeric min_fee
        numeric tier_threshold
        numeric tier_low_fee
        numeric tier_high_fee
    }

    PROMOTIONS {
        uuid id PK
        uuid biller_id FK
        date start_date
        date end_date
        boolean active
    }

    PAYMENTS {
        uuid id PK
        varchar reference UK "sent to biller"
        uuid customer_id FK
        uuid agent_id FK "nullable"
        uuid service_id FK
        numeric amount "bill amount"
        numeric fee
        numeric total "amount + fee"
        varchar status "Initiated, FundsHeld, SentToBiller, Completed, Failed, Unknown, Rejected, Refunded"
        varchar failure_reason
        int retry_count "0 to 3 re-queries"
        timestamp next_retry_at
        json request_fields "meter or phone number"
        timestamp created_at
        timestamp updated_at
    }

    PAYMENT_STATE_HISTORY {
        uuid id PK
        uuid payment_id FK
        varchar from_status
        varchar to_status
        varchar reason
        timestamp changed_at
    }

    IDEMPOTENCY_KEYS {
        uuid id PK
        uuid customer_id FK
        varchar idem_key "UNIQUE with customer_id"
        varchar request_hash
        uuid payment_id FK
        timestamp expires_at "24 hours, configurable"
    }

    BILLER_CALLBACKS {
        uuid id PK
        uuid payment_id FK
        varchar biller_reference
        varchar result "success, failed"
        boolean ignored "duplicate or late"
        boolean flagged_for_support
        timestamp received_at
    }

    REFUND_REQUESTS {
        uuid id PK
        uuid payment_id FK
        uuid requested_by FK
        uuid decided_by FK "support employee"
        varchar status "PENDING, APPROVED, REJECTED"
        varchar reason
        timestamp created_at
        timestamp decided_at
    }

    NOTIFICATIONS {
        uuid id PK
        uuid user_id FK
        uuid payment_id FK
        varchar channel "SMS, EMAIL, PUSH"
        varchar status "PENDING, SENT, UNDELIVERED"
        int attempts
        timestamp next_retry_at
        timestamp created_at
    }

    AUDIT_LOGS {
        uuid id PK
        uuid actor_id FK "who"
        varchar action "what"
        varchar entity_type
        uuid entity_id
        json old_value
        json new_value
        numeric amount
        varchar reason "why"
        timestamp created_at "when"
    }

    SYSTEM_SETTINGS {
        uuid id PK
        varchar setting_key UK "basic_daily_limit, agent_commission_rate"
        varchar setting_value
        uuid updated_by FK
        timestamp updated_at
    }

    SETTLEMENT_FILES {
        uuid id PK
        uuid biller_id FK
        date business_date
        varchar file_name
        timestamp received_at
    }

    SETTLEMENT_RECORDS {
        uuid id PK
        uuid settlement_file_id FK
        varchar biller_reference
        numeric amount
        varchar biller_status
    }

    RECONCILIATION_REPORTS {
        uuid id PK
        uuid settlement_file_id FK
        date business_date
        timestamp generated_at
    }

    RECONCILIATION_ITEMS {
        uuid id PK
        uuid report_id FK
        uuid payment_id FK "nullable"
        varchar difference_type "MISSING_IN_PAYLINK, FAILED_BUT_SETTLED, UNKNOWN_NOT_SETTLED"
        boolean flagged_for_support
    }

    USERS ||--o| WALLETS : owns
    WALLETS ||--o{ LEDGER_ENTRIES : records
    PAYMENTS ||--o{ LEDGER_ENTRIES : generates
    USERS ||--o{ PAYMENTS : "makes (customer)"
    USERS |o--o{ PAYMENTS : "pays for customer (agent)"
    BILLERS ||--o{ BILLER_SERVICES : offers
    BILLER_SERVICES ||--o{ SERVICE_REQUIRED_FIELDS : requires
    BILLER_SERVICES ||--o{ PAYMENTS : "paid for"
    BILLERS ||--o{ FEE_RULES : "priced by"
    BILLERS ||--o{ PROMOTIONS : has
    PAYMENTS ||--o{ PAYMENT_STATE_HISTORY : "state changes"
    PAYMENTS ||--o| IDEMPOTENCY_KEYS : "guarded by"
    USERS ||--o{ IDEMPOTENCY_KEYS : owns
    PAYMENTS ||--o{ BILLER_CALLBACKS : receives
    PAYMENTS ||--o{ REFUND_REQUESTS : "may have"
    USERS ||--o{ REFUND_REQUESTS : requests
    PAYMENTS ||--o{ NOTIFICATIONS : triggers
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : performs
    USERS ||--o{ SYSTEM_SETTINGS : "updates"
    BILLERS ||--o{ SETTLEMENT_FILES : sends
    SETTLEMENT_FILES ||--o{ SETTLEMENT_RECORDS : lists
    SETTLEMENT_FILES ||--o| RECONCILIATION_REPORTS : "compared into"
    RECONCILIATION_REPORTS ||--o{ RECONCILIATION_ITEMS : contains
    PAYMENTS |o--o{ RECONCILIATION_ITEMS : "flagged in"
```