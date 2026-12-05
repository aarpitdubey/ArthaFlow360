# Production AI Engineering in the Trenches: Building an Observable Transaction Analyzer & Financial Advisor with Pydantic AI, EURI, and Logfire

*By a Senior Forward Deployed Engineer*

When a customer swipes a card at 3:47 AM in Reykjavik for `$4,850.00`—or asks an AI advisor to build a wealth and budgeting plan—a "good enough" demo prompt falls apart in production. In enterprise Forward Deployed Engineering (FDE), the difference between a lab experiment and a system that earns trust in real customer environments comes down to three things: **context-aware decision logic**, **strict schema contracts**, and **end-to-end observability**.

Over the course of building our **Transaction Analyzer (Single Agent)** and **Financial Advisor** workflows, we took an agentic pipeline from raw exploration to structured outputs, FastAPI service integration, and Pydantic Logfire telemetry—while hitting and solving the exact real-world failure modes that show up when swapping model providers (`euri-auto` via `https://api.euron.one/api/v1/euri`) and wiring everything into a production codebase.

This guide walks through the architecture, implementation patterns, debugging lessons, and production practices behind the project.

---

## 1. Why Context Beats Static Thresholds in Real-World AI

A naive fraud or risk engine flags every high-dollar transaction using a static rule (for example, "flag anything over `$1,000`"). In practice, static thresholds create alert fatigue and false positives.

Consider two customers from our dataset (`capstone_01_customers.json`, which holds **50 customers** and **256 historical transactions**):

* **`CUST-0001` (Taylor Smith):** Based in Bangalore, India, with modest historical transactions (`$22.56` to `$214.88`, all in India). A `$42,222.50` grocery purchase in Singapore on a Saturday afternoon—or `$4,850.00` at an electronics store in Reykjavik at 3:47 AM—is a clear anomaly relative to baseline behavior.
* **`CUST-0013` (Wei Patel):** Based in Munich, Germany, with established high-value transactions (`$591.71` to `$1,194.58` across entertainment, dining, and groceries). A `$950.00` fine-dining charge in Munich during normal evening hours aligns with historical spending patterns and should **not** be flagged as anomalous.

To enforce this behavior reliably, we give the agent **dependency-injected customer records** (`CustomerRecords`) and explicit tool-first instructions: look up the customer's profile and transaction history via tools before scoring risk, compare country, amount, and timing against actual history, and avoid flagging large amounts solely because they are large when they fit the customer's established pattern.

---

## 2. Core Architecture: Structured Schemas, Dependency Injection, and Shared Model Config

### Centralized Provider & Model Configuration (`euri-auto`)

In multi-module applications and FastAPI services (such as `financial_advisor` with `demo.py` and `main.py` exposing `POST /advise/{id}` and `POST /advise`), hardcoding model strings and client setups across files quickly creates drift. Centralizing provider initialization in one shared module gives every agent and route a single source of truth:

```python
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

# Load .env reliably regardless of current working directory
env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=env_path, override=True)

EURI_BASE_URL = "https://api.euron.one/api/v1/euri"
EURI_MODEL_NAME = os.getenv("EURI_MODEL", "euri-auto")


def get_euri_model() -> OpenAIChatModel:
    api_key = (os.getenv("EURI_API_KEY") or "").strip()
    if not api_key.startswith("euri-"):
        raise RuntimeError(
            "Invalid or missing EURI_API_KEY. Keys must start with 'euri-'."
        )

    provider = OpenAIProvider(
        base_url=EURI_BASE_URL,
        api_key=api_key,
    )
    return OpenAIChatModel(EURI_MODEL_NAME, provider=provider)


def configure_logfire() -> bool:
    """Enable Logfire tracing if a token/API key is set. Returns whether it was enabled."""
    logfire_token = (
        os.getenv("LOGFIRE_TOKEN") or os.getenv("LOGFIRE_API_KEY") or ""
    ).strip()
    if not logfire_token:
        return False

    import logfire

    logfire.configure(token=logfire_token)
    logfire.instrument_pydantic_ai()
    return True


model = get_euri_model()
```

### Typed Outputs & Readability Formatting

Rather than parsing free-form prose with fragile regexes, Pydantic AI enforces typed Pydantic models (`TransactionAnalysis`, `AdvisorReport`, `FinancialProfile`, etc.). Adding a formatting helper on the output model keeps terminal and notebook logs clean and scannable for human reviewers:

```python
from enum import Enum
from pydantic import BaseModel, Field


class TransactionCategory(str, Enum):
    groceries = "groceries"
    dining = "dining"
    travel = "travel"
    utilities = "utilities"
    entertainment = "entertainment"
    shopping = "shopping"
    other = "other"


class TransactionAnalysis(BaseModel):
    category: TransactionCategory
    amount: float = Field(gt=0)
    fraud_risk_score: int = Field(
        ge=0, le=100, description="0 = no risk, 100 = certain fraud"
    )
    flagged: bool
    reasoning: str

    def format_report(self, title: str | None = None) -> str:
        status = "FLAGGED" if self.flagged else "CLEAR"
        header = f"=== {title} ===" if title else "=== Transaction Analysis ==="
        sentences = [
            s.strip() for s in self.reasoning.split(". ") if s.strip()
        ]
        formatted_reasoning = "\n  ".join(
            s if s.endswith(".") else f"{s}." for s in sentences
        )
        return (
            f"{header}\n"
            f"- Status:     {status}\n"
            f"- Risk Score: {self.fraud_risk_score}/100\n"
            f"- Category:   {self.category.value.title()}\n"
            f"- Amount:     ${self.amount:,.2f}\n"
            f"- Reasoning:\n"
            f"  {formatted_reasoning}"
        )
```

---

## 3. Single-Agent Transaction Analyzer Implementation

Here is the complete single-agent workflow wiring `CustomerRecords`, tool calls (`get_customer_profile` and `get_customer_transaction_history`), and scenario evaluations together:

```python
import json
import os
from dataclasses import dataclass

import logfire
import nest_asyncio
from dotenv import load_dotenv
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

nest_asyncio.apply()
load_dotenv(override=True)


def configure_observability() -> None:
    token = (os.getenv("LOGFIRE_TOKEN") or os.getenv("LOGFIRE_API_KEY") or "").strip()
    if token:
        logfire.configure(token=token)
        logfire.instrument_pydantic_ai()
        print("Logfire tracing enabled.")
    else:
        logfire.configure(send_to_logfire=False)
        logfire.instrument_pydantic_ai()
        print("Logfire running locally without cloud export (no token set).")


configure_observability()

euri_provider = OpenAIProvider(
    base_url="https://api.euron.one/api/v1/euri",
    api_key=os.getenv("EURI_API_KEY"),
)
model = OpenAIChatModel("euri-auto", provider=euri_provider)

with open("capstone_01_customers.json", encoding="utf-8") as f:
    CUSTOMERS = json.load(f)


@dataclass
class CustomerRecords:
    customers: dict


records = CustomerRecords(customers=CUSTOMERS)

transaction_agent = Agent(
    model,
    deps_type=CustomerRecords,
    output_type=TransactionAnalysis,
    system_prompt=(
        "You are a bank's transaction analysis system. "
        "Given a raw transaction description that includes a customer_id, "
        "you MUST call your tools first to look up that customer's "
        "profile and past transaction history before deciding anything. "
        "Compare the new transaction's country, amount, and timing "
        "against their real history. Flag anything "
        "genuinely inconsistent with their pattern: "
        "a country they have never transacted in, "
        "an amount far outside their normal range, "
        "or odd timing combined with either. "
        "Do NOT flag a large amount just because it is large "
        "if it matches how this specific customer normally spends."
    ),
)


@transaction_agent.tool
def get_customer_profile(ctx: RunContext[CustomerRecords], customer_id: str) -> dict:
    """Look up a customer's profile (name, home city/country, member since) by customer_id."""
    customer = ctx.deps.customers.get(customer_id)
    if not customer:
        return {"error": f"No customer found with id {customer_id}"}
    return {k: v for k, v in customer.items() if k != "transactions"}


@transaction_agent.tool
def get_customer_transaction_history(
    ctx: RunContext[CustomerRecords], customer_id: str
) -> list:
    """Return a customer's past transactions (city, country, category, amount) by customer_id."""
    customer = ctx.deps.customers.get(customer_id)
    if not customer:
        return [{"error": f"No customer found with id {customer_id}"}]
    return customer["transactions"]
```

### Evaluation Scenarios (Flagged & Non-Flagged Boundaries)

```python
def _max_amount(customer_id: str) -> float:
    return max(t["amount"] for t in CUSTOMERS[customer_id]["transactions"])


normal_customer_id = "CUST-0001"
high_spender_id = max(CUSTOMERS, key=_max_amount)
low_spender_id = min(CUSTOMERS, key=_max_amount)

# Scenario 1 — Extreme amount + foreign country for modest spender (Flagged)
res1 = transaction_agent.run_sync(
    f"A $42,222.50 grocery store purchase in Singapore, on a Saturday afternoon. "
    f"Customer ID: {normal_customer_id}.",
    deps=records,
)
print(res1.output.format_report("Scenario 1 — Foreign High-Value Anomaly"))

# Scenario 2 — Foreign country + odd hour + large electronics purchase (Flagged)
res2 = transaction_agent.run_sync(
    f"Card charge of $4,850.00 at an electronics store in Reykjavik, Iceland, at 3:47 AM local "
    f"time. Customer ID: {normal_customer_id}.",
    deps=records,
)
print(res2.output.format_report("Scenario 2 — Late-Night Foreign Charge"))

# Scenario 3 — Extreme outlier even for high spender (Flagged)
res3 = transaction_agent.run_sync(
    f"Card charge of $9,000,000.00 at an electronics store in the customer's home "
    f"city, on a weekday afternoon. Customer ID: {high_spender_id}.",
    deps=records,
)
print(res3.output.format_report("Scenario 3 — Extreme Magnitude Outlier"))

# Scenario 4 — 9x spike in home city for low spender (Flagged)
low_spender_amount = round(_max_amount(low_spender_id) * 9, 2)
res4 = transaction_agent.run_sync(
    f"Card charge of ${low_spender_amount:,.2f} at a jewelry store in the customer's home city, "
    f"on a Tuesday morning. Customer ID: {low_spender_id}.",
    deps=records,
)
print(res4.output.format_report("Scenario 4 — Low-Spender Category & Amount Spike"))

# Scenario 5 — Legitimate high-value purchase consistent with history (Clear)
res5 = transaction_agent.run_sync(
    f"Card charge of $950.00 at a fine dining restaurant in "
    f"{CUSTOMERS[high_spender_id]['home_city']}, {CUSTOMERS[high_spender_id]['home_country']}, "
    f"at 8:15 PM local time. Customer ID: {high_spender_id}.",
    deps=records,
)
print(res5.output.format_report("Scenario 5 — Legitimate High-Value Purchase"))
```

---

## 4. Battle-Tested Fixes for Real-World Failure Modes

When moving from a single happy-path prompt to multi-agent orchestration and live HTTP endpoints, four issues came up—and each has a clean, permanent fix:

| Failure Mode | Root Cause | Production Fix |
| :--- | :--- | :--- |
| **`ValidationError: Input should be an object` (`input_type=str`)** on nested sub-models (`risk`, `budget`, `emergency_fund`) | The underlying model returned nested JSON objects serialized as JSON strings inside tool/output arguments. | Add a `@field_validator(..., mode="before")` on the parent Pydantic model (`AdvisorReport`) that calls `json.loads(value)` whenever `isinstance(value, str)`. |
| **`NameError: name 'Field' is not defined`** in `models.py` | `Field` was referenced on schema attributes (`monthly_income: float = Field(gt=0)`) without being imported from `pydantic`. | Explicitly import `Field` (and `field_validator` / `json` where needed) at the top of `models.py`. |
| **`401 authentication_error` (`invalid_api_key_format`)** in FastAPI / Uvicorn | `EURI_API_KEY` was missing from the server's working directory `.env`, lacked the `euri-` prefix, or Uvicorn needed a restart after `.env` changes. | Load `.env` explicitly with `override=True`, validate `api_key.startswith("euri-")` at startup, and restart Uvicorn after updating environment variables. |
| **Logfire `401 Invalid token` warning** | Stale token in environment, extra whitespace/quotes, or mismatched project/token. | Strip tokens (`LOGFIRE_TOKEN` / `LOGFIRE_API_KEY`), generate a fresh project token or create a dedicated Logfire project (`logfire projects new <name>`), restart the kernel, and fall back gracefully to `send_to_logfire=False` when offline or unauthenticated. |

### Defensive Validator for Double-Serialized Nested JSON

```python
import json
from typing import Any
from pydantic import BaseModel, field_validator


class AdvisorReport(BaseModel):
    # Define your nested sub-models: risk, budget, emergency_fund, etc.
    risk: Any
    budget: Any
    emergency_fund: Any

    @field_validator("risk", "budget", "emergency_fund", mode="before")
    @classmethod
    def _parse_stringified_json(cls, value: Any) -> Any:
        if isinstance(value, str):
            return json.loads(value.strip())
        return value
```

---

## 5. Senior FDE Checklist Before Shipping to Clients

1. **Test both sides of your decision boundary:** Always run adversarial and baseline cases—an obvious anomaly (`CUST-0001` abroad at 3:47 AM), an extreme amount (`CUST-0047` low-spender), and a legitimate high-value match (`CUST-0013` high-spender in home city).
2. **Fail fast on configuration at startup:** Validate required API keys (`EURI_API_KEY`) and `.env` paths before serving traffic so requests fail cleanly with clear diagnostics rather than buried ASGI errors.
3. **Instrument every agent and tool span:** Keep Logfire wired to Pydantic AI so you can inspect tool arguments, model latency, token usage, and validation retries on every trace.
4. **Separate environments and projects:** Use dedicated Logfire projects and clean `.env` files per workload so experiment noise never pollutes production or capstone telemetry.
