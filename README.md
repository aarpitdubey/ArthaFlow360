# Capstone 2 — Financial Advisor (Multi-Agent via Agent Delegation)

Unlike the rest of Module 7, this capstone is a standalone modular Python project (FastAPI service), not a notebook — a deliberate exception, see `code/07-pydantic-ai/docs/00-module-overview.md`.

pydantic-ai's own documented multi-agent pattern: **Agent Delegation**. One orchestrator agent's tools each call a specialist agent, then control returns to the orchestrator, which combines all three into one validated `AdvisorReport`. Each specialist now also has its own tool (an interest-rate benchmark, a savings-rate benchmark, an emergency-fund-length benchmark) so they check a real value instead of just reasoning over the numbers in the prompt.

## Structure

```
profiles.json          # 15 pre-built synthetic financial profiles — loaded as-is, not written in code
financial_advisor/
    config.py            # .env loading, Vertex AI model, Logfire setup
    data.py               # loads profiles.json + holds the benchmark tables
    models.py             # FinancialProfile (input) + RiskAssessment/BudgetPlan/EmergencyFundPlan/AdvisorReport (outputs)
    specialists.py         # risk_agent, budget_agent, savings_agent — each with its own tool
    advisor.py             # the orchestrator agent + its three delegation tools + get_advice()
static/                   # simple HTML/CSS/JS frontend (index.html, style.css, app.js) — served by main.py
main.py                   # FastAPI app wrapping get_advice(), also serves the frontend at "/"
demo.py                    # zero-server script: runs 4 contrasting profiles and prints the results
```

## Frontend

`main.py` mounts `static/` and serves `static/index.html` at `/`, so the browser UI and the API
run on the exact same `uvicorn` process — there's no separate frontend server or build step.

Pick a profile from the left column, review their financial snapshot in the middle, then click
**"Get AI Advisor Report"** to run the full delegated pipeline (`POST /advise/{customer_id}`) and
see the risk / budget / emergency-fund results rendered on the right.

## Setup

From `code/07-pydantic-ai/` (one level up), make sure `.env` is filled in and dependencies are installed — see that folder's `README.md`. This project reuses that same `.env`; it does not need its own.

## Running it

**Fastest way to see it work — no server needed:**
```bat
python demo.py
```

**As a FastAPI service (with the frontend):**
```bat
uvicorn main:app --reload
```
Then visit `http://127.0.0.1:8000/` for the HTML/CSS/JS frontend, or `http://127.0.0.1:8000/docs`
for the interactive Swagger UI, or call the API directly:
```bat
curl http://127.0.0.1:8000/profiles
curl -X POST http://127.0.0.1:8000/advise/FA-005
```

## Why FastAPI here specifically

Every other piece of this module is a notebook — deliberately so, since the module is about teaching concepts with small examples. This capstone is the one place we show what "the next step" looks like: the exact same agents, wrapped behind a real HTTP API instead of a notebook cell, which is how a project like this would actually get shipped and called by something else.
