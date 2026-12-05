# From Raw Profiles to Reviewable Advice: A Production Multi-Agent Financial Advisor

_29 November 2026_

**A financial advisor application fails in production for one reason above all others: its numbers cannot be trusted.** This blog documents how we built the FinancialAdvisor service for a client organisation as a multi-agent system on the EURI API, how we grounded every recommendation in deterministic Python tools instead of model arithmetic, and which failure modes we had to fix before go-live.

## The engagement

The client is a mid-sized retail wealth advisory firm. Their advisors were spending the first forty minutes of every client meeting manually assembling a picture from income statements, loan schedules, and savings balances, then writing recommendations from scratch. The ask was narrow and specific: an internal tool that ingests a client profile and returns a structured, reviewable draft covering risk positioning, a monthly budget split, and emergency-fund readiness. Advisors review and sign off. Nothing reaches a client unreviewed.

We scoped this as an AI Forward Deployed Engineer engagement: a working system in the client's environment, running against real profiles, with the failure modes already handled. The result is a FastAPI service backed by Pydantic AI, with one orchestrator agent delegating to three specialists over the EURI API.

## Why multi-agent instead of one long prompt

The first prototype was a single prompt asking for all three analyses at once. It produced plausible prose and unreliable numbers. A single model call asked to reason about risk, budgeting, and emergency funds simultaneously has no way to guarantee that the arithmetic in its budget section agrees with the arithmetic in its risk section.

Splitting the work fixed this. Each specialist receives only the inputs it needs and calls a deterministic Python function for every figure it reports. The orchestrator composes the three outputs into one typed report. This is the core architectural decision, and everything downstream depends on it.

```mermaid
flowchart TD
    profile["Client profile (validated)"]
    orch["Orchestrator agent"]
    risk["Risk specialist"]
    budget["Budget specialist"]
    emergency["Emergency-fund specialist"]
    tools["Deterministic tool layer"]
    report["AdvisorReport (typed)"]
    api["FastAPI endpoint"]

    profile --> orch
    orch --> risk
    orch --> budget
    orch --> emergency
    risk --> tools
    budget --> tools
    emergency --> tools
    tools --> report
    report --> api
```

## Question 1: where do the numbers come from?

**The question the client's compliance lead asked first:** if the model writes the recommendation, what stops it from inventing a debt-to-income figure?

**The answer:** the model never performs arithmetic. Every number in the final report is returned by a Python function, and the model's job is limited to selecting which function to call and explaining the result in prose.

**The solution** is a tool layer with plain, testable functions. Debt-to-income, disposable income, allocation splits, and emergency-fund months are all computed here.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class FinancialProfile:
    age: int
    monthly_income: float
    monthly_expenses: float
    existing_emi: float
    savings_balance: float
    dependents: int = 0

def disposable_income(p: FinancialProfile) -> float:
    return p.monthly_income - p.monthly_expenses - p.existing_emi

def debt_to_income(p: FinancialProfile) -> float:
    if p.monthly_income <= 0:
        raise ValueError("monthly_income must be positive")
    return (p.existing_emi / p.monthly_income) * 100

def emergency_fund_months(p: FinancialProfile) -> float:
    essential = p.monthly_expenses + p.existing_emi
    if essential <= 0:
        raise ValueError("essential monthly outflow must be positive")
    return p.savings_balance / essential
```

**The step we took to make this stick:** every tool is a pure function of a frozen dataclass. No I/O, no model calls, no hidden state. That means the whole calculation layer is covered by ordinary unit tests, and the compliance team can read the arithmetic without reading any prompt text.

## Question 2: how do we stop the model drifting off the schema?

**The question from the engineering side:** a free-form response is unusable to the front end. How do we guarantee the shape?

**The answer:** Pydantic AI validates the agent's output against a declared model, and a validation failure is retried rather than passed downstream.

**The solution** is a typed contract for the report and each section.

```python
from pydantic import BaseModel, Field

class RiskSection(BaseModel):
    debt_to_income_pct: float = Field(ge=0)
    risk_band: str = Field(pattern="^(low|moderate|high)$")
    reasoning: str

class BudgetSection(BaseModel):
    disposable_income: float
    essentials: float
    savings: float
    discretionary: float

class EmergencySection(BaseModel):
    months_covered: float = Field(ge=0)
    target_months: int = 6
    shortfall: float

class AdvisorReport(BaseModel):
    risk: RiskSection
    budget: BudgetSection
    emergency: EmergencySection
    assumptions: list[str]
```

**The step we took:** the front end renders directly from `AdvisorReport`. If the model returns a risk band outside the allowed set, validation fails and the call is retried before anything reaches the advisor's screen. The report never arrives half-formed.

## Question 3: how does this actually run for a client?

**The question from the deployment side:** how do we serve this inside the client's network without exposing keys or coupling the front end to the agent internals?

**The answer:** a FastAPI service holds the credentials, exposes one endpoint, and returns the validated model as JSON.

**The solution** is a thin serving layer. The EURI API key lives in the environment, never in the repository.

```python
import os
from fastapi import FastAPI, HTTPException
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIModel

app = FastAPI(title="FinancialAdvisor")

model = OpenAIModel(
    "euri-auto",
    base_url="https://api.euron.one/api/v1/euri",
    api_key=os.environ["EURI_API_KEY"],
)

advisor = Agent(model, output_type=AdvisorReport, tools=[...])

@app.post("/analyze", response_model=AdvisorReport)
async def analyze(profile: FinancialProfile) -> AdvisorReport:
    try:
        result = await advisor.run(profile)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="advisor unavailable") from exc
    return result.output
```

**The step we took:** the service returns a 502 with a generic message on upstream failure rather than leaking the provider error. Advisors see "try again", the operator sees the real cause in the logs.

## Question 4: how do we know what the agents actually did?

**The question from the operations team:** when a report looks wrong, how do we trace which agent produced which figure?

**The answer:** structured tracing on every agent run, with the tool call and its arguments recorded.

**The solution** is Logfire instrumentation, which is optional and off by default in local development.

```python
import logfire

logfire.configure(token=os.environ.get("LOGFIRE_TOKEN"))
logfire.instrument_pydantic_ai()
```

**The step we took:** we kept tracing out of the request path for unit tests. A test run makes no network calls, so the calculation layer stays fast and deterministic in CI.

## The failure modes we fixed before go-live

| Failure mode            | What we saw in testing                              | The fix                                                                         |
| ----------------------- | --------------------------------------------------- | ------------------------------------------------------------------------------- |
| Model arithmetic        | Budget totals drifted from the risk section         | All figures come from the tool layer; the model explains, it does not calculate |
| Division by zero        | Zero-income test profile crashed the risk agent     | Explicit guards raising `ValueError` in every ratio function                  |
| Schema drift            | Risk band returned as free text ("fairly low")      | `Field(pattern=...)` on the band, with retry on validation failure            |
| Key exposure            | A committed `.env` with a live key in the repo    | Keys moved to environment variables, the committed file rotated and removed     |
| Silent upstream failure | Provider error surfaced as a 500 with a stack trace | Caught and returned as a 502 with a generic message                             |

## What we would tell the next team

The single decision that made this system reviewable was moving every number out of the model and into tested Python. The model's value here is language and structure, not computation, and treating it that way removed the entire class of accuracy complaints that would otherwise have blocked sign-off.

The second decision was the typed contract. Once `AdvisorReport` existed, the front end, the tests, and the compliance review all had one artifact to agree on.

> **Key point:**
> in a regulated domain, let the model write and let deterministic code count.

Two things remain the client's responsibility, not ours. Advisors review every draft before it reaches a client, and the system is described to end users as a drafting aid, not as financial advice. The tool shortens the assembly work; the professional judgement stays with the professional.
