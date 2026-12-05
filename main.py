"""FastAPI service for Capstone 2. Run with:

    uvicorn main:app --reload

Then try:
    GET  /profiles                -> list the 15 synthetic demo profiles
    GET  /profiles/FA-005         -> one profile's raw input data
    POST /advise/FA-005           -> run the full delegated multi-agent pipeline on it
    POST /advise                  -> same, but with a custom FinancialProfile in the body
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from financial_advisor.advisor import get_advice
from financial_advisor.config import configure_logfire
from financial_advisor.data import PROFILES, get_profile
from financial_advisor.models import AdvisorReport, FinancialProfile


logfire_enabled = configure_logfire()

app = FastAPI(
    title="Financial Advisor",
    description=(
        "Module 7 (Pydantic AI) capstone: a multi-agent financial advisor built with "
        "pydantic-ai's Agent Delegation pattern. "
        f"Logfire tracing is {'ON' if logfire_enabled else 'OFF — set LOGFIRE_API_KEY to enable it'}."
    ),
)

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def serve_frontend():
    """The simple HTML/CSS/JS frontend — same origin as the API, so no CORS needed."""
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/profiles")
def list_profiles():
    """Every synthetic profile's id and name, so you know what to pass to /advise/{customer_id}."""
    return [{"customer_id": p.customer_id, "name": p.name} for p in PROFILES]


@app.get("/profiles/{customer_id}", response_model=FinancialProfile)
def read_profile(customer_id: str):
    profile = get_profile(customer_id)
    if profile is None:
        raise HTTPException(status_code=404, detail=f"No profile with id {customer_id}")
    return profile

@app.post("/advise/{customer_id}", response_model=AdvisorReport)
async def advise_existing(customer_id: str):
    """Run the full risk/budget/emergency-fund delegated pipeline on one of the 15 demo profiles."""
    profile = get_profile(customer_id)
    if profile is None:
        raise HTTPException(status_code=404, detail=f"No profile with id {customer_id}")
    return await get_advice(profile)


@app.post("/advise", response_model=AdvisorReport)
async def advise_custom(profile: FinancialProfile):
    """Same pipeline, but for a financial profile you provide directly 
    in the request body."""
    return await get_advice(profile)
