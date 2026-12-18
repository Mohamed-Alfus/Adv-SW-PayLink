# Pattern note: Strategy (service fees)

> Draft prepared with Claude Sonnet 5.5. Author: Ahad. Read every line and change anything that
> does not match what you really did before you submit.

## 1. The problem

PayLink charges a different service fee for each kind of bill: a fixed 2.50 EGP (electricity,
water), 1.5% with a 1 EGP minimum (mobile top-up), and a tiered fee (internet: 2 EGP up to 200,
4 EGP above). The rules change often and a new biller can bring a new rule. The fee code must
not grow a new `if` every time.

## 2. The code before (the simple baseline we compared against)

This is the straightforward version we did not keep. It is written here only to show the problem.

```python
def calculate_fee(biller: str, amount: Decimal) -> Decimal:
    if biller in ("ElectroCo", "AquaCo"):
        return Decimal("2.50")
    if biller == "TopUpNet":
        return max((amount * Decimal("0.015")).quantize(Decimal("0.01")), Decimal("1.00"))
    if biller == "NetCo":
        return Decimal("2.00") if amount <= Decimal("200.00") else Decimal("4.00")
    raise KeyError(biller)
```

Problems: every new rule edits this function, the numbers are inside the code, and each rule
cannot be tested alone.

## 3. The AI refactoring prompt and answer

**Prompt (structured version):** Role: developer on Module A. Context: PayLink fee rules from
section 2.6 of the brief. Constraints: Python 3.12, `Decimal` only, tests first, one class per
kind of fee, numbers not hard-coded. Output format: pytest tests, then the classes.

**Answer:** a `FeeStrategy` base class with `calculate(amount)`, and three classes: `FixedFee`,
`PercentageFee`, `TieredFee`. A `FeeCalculator` picks the strategy of each biller, applies the
promotion (fee 0 inside the dates) and computes the agent commission (40% of the fee).

## 4. Our critique of the AI answer

- **Unnecessary layer:** `FeePolicy` only wraps one strategy. It adds a class and no behaviour.
  It could be removed, or kept only if a policy gets more fields later.
- **Hard-coded names:** `build_fee_calculator` maps the biller names (`"ElectroCo"`, `"TopUpNet"`)
  to strategies inside code. A new biller still needs a code change here. The fee rule should
  come from configuration or from the `fee_rules` table of the ER diagram.
- **Promotion is not a strategy:** it is handled next to the strategies, with dates, so the
  strategies stay simple. Another design is a decorator strategy `PromotionFee(wrapped, dates)`.
  We kept the first one because the test is simpler, but it is a choice, not the only answer.
- **Too strict on types:** `_require_decimal` also refuses `int`. This protects the money rule
  (never float) but the API must always convert to `Decimal` first.
- **Rounding rule chosen by the AI:** `ROUND_HALF_UP` to 2 decimals. The brief does not say which
  rounding to use. We accepted it and wrote a test (123.45 gives 1.85, 100.50 gives 1.51).

## 5. The final code

`app/fees/strategies.py` (the strategies), `app/fees/calculator.py` (promotion and commission).

## 6. Where the pattern lives

| Pattern | Folders |
|---|---|
| Strategy | `app/fees/`, `tests/fees/` |
