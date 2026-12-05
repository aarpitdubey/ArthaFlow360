# Why the data model comes first

_29 November 2026_

Yes — a finance blog lands much harder when the reader can copy a working snippet and see the number move. Below is the full code layer for the post, written as five drop-in blocks that sit inside your existing narrative: a profile data model, a debt-to-income function, a mock agent decision rule, a `FinancialAdvisorAgent` class that ties them together, and a short integration note on where each block belongs in the prose.

```python
from dataclasses import dataclass, field, asdict
from typing import Optional

@dataclass
class FinancialProfile:
    """A single user's financial snapshot. All amounts in rupees."""
    age: int
    monthly_income: float                 # take-home income per month
    monthly_expenses: float               # rent, food, transport, utilities
    existing_emi: float                   # total current loan repayments
    savings_balance: float = 0.0          # liquid savings
    risk_tolerance: str = "moderate"      # "low" | "moderate" | "high"
    goal: Optional[str] = None            # e.g. "house", "retirement"

    @property
    def disposable_income(self) -> float:
        """Money left after expenses and EMIs, before any new saving."""
        return self.monthly_income - self.monthly_expenses - self.existing_emi

    def to_dict(self) -> dict:
        d = asdict(self)
        d["disposable_income"] = self.disposable_income
        return d
```

## Why the data model comes first

Every downstream calculation is only as trustworthy as the shape of the input. Two decisions in the class above matter more than they look.

**Separating ****`monthly_expenses`**** from ****`existing_emi`** keeps the debt-to-income ratio honest. If you fold EMIs into general expenses, you can no longer tell whether a user is over-leveraged or simply spending a lot on discretionary items — two problems with opposite fixes.

**Making ****`disposable_income`**** a property, not a stored field**, means it can never drift out of sync with its inputs. If the user edits their income, the value recomputes on read. Storing derived numbers is one of the most common bugs in financial code, because a stale cached value silently corrupts every decision built on top of it.

The `risk_tolerance` and `goal` fields are optional context that the decision layer reads but never computes from. Keeping them as plain strings (rather than an enum) keeps the snippet short for a blog, though in production you would validate them against a fixed set.

## The debt-to-income function

```python
def debt_to_income(profile: FinancialProfile) -> dict:
    """
    DTI = total monthly debt payments / gross monthly income.
    Lenders typically treat > 40% as a red flag.
    """
    if profile.monthly_income <= 0:
        raise ValueError("monthly_income must be positive")

    dti = profile.existing_emi / profile.monthly_income
    return {
        "dti": round(dti, 4),
        "dti_percent": round(dti * 100, 2),
        "band": _dti_band(dti),
    }

def _dti_band(dti: float) -> str:
    if dti < 0.20:
        return "healthy"
    if dti < 0.40:
        return "manageable"
    return "over-leveraged"
```

The formula is deliberately narrow: it uses *existing EMIs* over *income*, not total expenses over income. That is the number lenders actually look at, so a blog that promises "the same DTI your bank uses" must match their definition. The `_dti_band` helper translates the raw ratio into language a reader can act on — a bare `0.43` means nothing to most people, but "over-leveraged" does.

The guard clause at the top is not decoration. Dividing by zero crashes the whole request, and in a live advisory tool a crash on one malformed profile can take down the batch. Fail loudly at the boundary, not silently in the middle.

## A mock agent decision rule for savings allocation

```python
def allocate_savings(profile: FinancialProfile) -> dict:
    """
    Simple rule-based 'agent'. Returns how the monthly surplus
    should be split across emergency fund, debt prepayment and investing.
    """
    surplus = profile.disposable_income
    if surplus <= 0:
        return {
            "surplus": round(surplus, 2),
            "action": "reduce_expenses",
            "note": "No surplus to allocate. Cut discretionary spend first.",
            "split": {},
        }

    dti = profile.existing_emi / profile.monthly_income

    # Rule 1: emergency fund first if it covers less than 3 months.
    months_buffer = profile.savings_balance / max(profile.monthly_expenses, 1)

    if months_buffer < 3:
        split = {"emergency_fund": 0.70, "debt_prepayment": 0.20, "invest": 0.10}
    elif dti > 0.40:
        split = {"emergency_fund": 0.20, "debt_prepayment": 0.60, "invest": 0.20}
    elif profile.risk_tolerance == "low":
        split = {"emergency_fund": 0.20, "debt_prepayment": 0.30, "invest": 0.50}
    else:
        split = {"emergency_fund": 0.10, "debt_prepayment": 0.20, "invest": 0.70}

    return {
        "surplus": round(surplus, 2),
        "action": "allocate",
        "months_buffer": round(months_buffer, 1),
        "split": {k: round(surplus * v, 2) for k, v in split.items()},
    }
```

This is where the "agent" label earns its place. The function is not a machine-learning model — it is a **priority ladder**, and that is exactly what makes it explainable. A reader can trace why a low-risk user with six months saved gets 50% into investments, and no one has to trust a black box.

The three rules encode real advisory logic. The emergency-fund rule fires first because liquidity prevents the debt spiral that follows any surprise expense. The DTI rule fires second because paying down a 12% loan is a guaranteed 12% return, better than most equity projections. Only then does risk tolerance shape the split. Order matters: reordering these branches changes the advice, so the sequence is part of the design, not an accident.

## The `FinancialAdvisorAgent` class

```python
class FinancialAdvisorAgent:
    """Wraps profile analysis into a single callable object."""

    def __init__(self, profile: FinancialProfile):
        self.profile = profile

    def budget_analysis(self) -> dict:
        dti = debt_to_income(self.profile)
        allocation = allocate_savings(self.profile)
        return {
            "profile": self.profile.to_dict(),
            "debt": dti,
            "allocation": allocation,
            "summary": self._summary(dti, allocation),
        }

    def _summary(self, dti: dict, allocation: dict) -> str:
        if allocation["action"] == "reduce_expenses":
            return (
                f"Your DTI is {dti['dti_percent']}% ({dti['band']}) and you have "
                f"no monthly surplus. Focus on cutting expenses before saving."
            )
        parts = ", ".join(f"{k}: Rs {v:,.0f}" for k, v in allocation["split"].items())
        return (
            f"DTI {dti['dti_percent']}% ({dti['band']}). "
            f"Allocate your Rs {allocation['surplus']:,.0f} surplus as — {parts}."
        )
```

A worked run makes the whole thing concrete. Take a 32-year-old earning Rs 90,000 a month, spending Rs 45,000, paying Rs 22,000 in EMIs, with Rs 80,000 saved.

```python
profile = FinancialProfile(
    age=32,
    monthly_income=90_000,
    monthly_expenses=45_000,
    existing_emi=22_000,
    savings_balance=80_000,
    risk_tolerance="moderate",
)

agent = FinancialAdvisorAgent(profile)
result = agent.budget_analysis()
print(result["summary"])
```

The arithmetic runs like this: disposable income is $90000 - 45000 - 22000 = 23000$. DTI is $22000 / 90000 = 0.2444$, or **24.44%**, which lands in the "manageable" band. The emergency buffer is $80000 / 45000 \approx 1.8$ months, below the 3-month threshold, so the first rule fires: 70% to emergency fund, 20% to debt prepayment, 10% to investing. That gives Rs 16,100, Rs 4,600 and Rs 2,300 respectively. The summary line reads:

```
DTI 24.44% (manageable). Allocate your Rs 23,000 surplus as —
emergency_fund: Rs 16,100, debt_prepayment: Rs 4,600, invest: Rs 2,300.
```

Notice the advice changed because of the *buffer*, not the DTI. A reader with the same income and DTI but Rs 400,000 saved would get the moderate-risk split instead. That contrast is worth showing in the post, because it teaches the priority-ladder idea better than any paragraph.

## Where each block sits in the narrative

| Blog section        | Code to place there                    | What the prose does around it              |
| ------------------- | -------------------------------------- | ------------------------------------------ |
| The problem         | None                                   | Sets up why generic advice fails           |
| Modelling the user  | `FinancialProfile`                   | Explains why derived values are properties |
| Measuring risk      | `debt_to_income`                     | Defines DTI and why lenders use it         |
| The agent's logic   | `allocate_savings`                   | Walks through the priority ladder          |
| Putting it together | `FinancialAdvisorAgent` + worked run | Shows one full call and its output         |
| Production notes    | Security block below                   | Flags what changes at scale                |

The integration rule is simple: **one idea, one block, then prose that reads the output**. Never paste two blocks back to back without explaining the connection, and always show the printed result after a runnable snippet so the reader sees cause and effect.

## Security and production notes

The snippets above are safe for a blog because they hold no secrets and touch no network. The moment you wire them to real user data, four things change.

**Never log raw profiles.** A `FinancialProfile` contains income, EMIs and balances — enough to profile a person. Log the DTI band, not the numbers.

**Validate at the boundary.** Wrap construction in a check that rejects negative income, absurd expenses and out-of-range ages before any math runs.

**Encrypt at rest and in transit.** Financial fields should sit in an encrypted column or a dedicated store, with TLS on every hop.

**Keep the decision layer pure.** `allocate_savings` takes a profile and returns a dict — no database, no API call. That purity is what makes it testable and auditable, and it is the single most important structural choice in the whole design.

## Common mistakes

**Storing ****`disposable_income`**** as a field.** It goes stale the moment income changes. Keep it a property.

**Blending EMIs into expenses.** You lose the DTI signal and give wrong advice to over-leveraged users.

**Treating the rule order as arbitrary.** Emergency fund before debt before investing is a deliberate ladder; shuffling it changes outcomes.

**Skipping the ****`surplus <= 0`**** branch.** Users with no surplus are the ones who most need a clear "cut expenses" message, not a silent zero split.

**Calling it an "AI agent" without saying it is rule-based.** In the blog, name it a *rule-based agent* so the reader knows there is no hidden model — that honesty is what makes the post authoritative.

If you want, I can also give you the same code as a downloadable `.py` file, or a pytest file that tests each function with the worked example above.
