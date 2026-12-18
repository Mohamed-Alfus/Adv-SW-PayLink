# Pattern note: Chain of Responsibility (fraud checks)

> Draft prepared with Claude Sonnet 5.5. Author: Ahad. Read every line and change anything that
> does not match what you really did before you submit.

## 1. The problem

Before a payment is accepted we check: is the account blocked, is the amount inside the single
payment limits (5 to 10,000 EGP), is the daily limit respected (5,000 basic, 30,000 verified),
and is the velocity rule respected (not more than 5 payments in 60 seconds, then a 10 minute
block). Support and the business want to add or reorder checks without touching the others.

## 2. The code before (the simple baseline we compared against)

```python
def check(ctx):
    if ctx.blocked_until and ctx.blocked_until > ctx.now:
        return "ACCOUNT_BLOCKED"
    if ctx.amount < 5 or ctx.amount > 10000:
        return "SINGLE_PAYMENT_LIMIT"
    limit = 30000 if ctx.level == "VERIFIED" else 5000
    if ctx.paid_today + ctx.amount > limit:
        return "DAILY_LIMIT"
    recent = [t for t in ctx.recent if ctx.now - t <= 60]
    if len(recent) >= 5:
        return "VELOCITY"
```

Problems: one long function, all the rules mixed, and a new rule means editing it.

## 3. The AI refactoring prompt and answer

**Prompt (structured version):** Role: developer on Module A. Context: fraud rules FR-18, FR-19
and FR-21 of the brief. Constraints: one class per rule, the first rejection stops the chain,
rules read the limits from constructor arguments, tests first. Output format: tests, then code.

**Answer:** four rule classes (`AccountBlockedRule`, `SingleAmountRule`, `DailyLimitRule`,
`VelocityRule`) with a `check(ctx)` method, and a `FraudChain` that runs them in order and returns
a `FraudResult`. A test shows that a fifth rule can be added without changing the others.

## 4. Our critique of the AI answer

- **Duck typing for the block time:** `VelocityRule` has a `block_duration` attribute and the
  chain reads it with `getattr`. It works but it is fragile. A cleaner design is for each rule to
  return a `Rejection(reason, block_until)` object.
- **The chain trusts the caller:** `paid_today` and `recent_payment_times` are computed by the
  payment engine. If the caller counts wrong (for example forgets payments in `Unknown`), the
  chain accepts a payment it should reject. Decision A-7 says to count Completed and held
  payments. This must be tested in Module B.
- **Check and hold are two steps:** the chain checks, then the wallet holds. Two requests at the
  same moment can both pass the daily limit. The wallet lock protects the balance but not this
  limit. A real database needs a transaction around both.
- **Order matters:** a blocked account is reported before the amount. We wrote a test for it, but
  the order is a business decision that nobody gave us.
- **Boundary choice:** a payment exactly 60 seconds old still counts (`<=`). The brief does not
  say. We chose it and wrote it down.

## 5. The final code

`app/fraud/chain.py`, tests in `tests/fraud/test_fraud_chain.py` (13 tests).

## 6. Where the pattern lives

| Pattern | Folders |
|---|---|
| Chain of Responsibility | `app/fraud/`, `tests/fraud/` |
