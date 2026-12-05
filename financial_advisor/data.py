"""Loads the pre-built profiles.json dataset (15 financial profiles covering deliberately
different situations: deep debt, healthy saver, near-retirement, recent grad, freelancer, ...)
and holds the benchmark tables the specialist agents' tools look values up in.
"""
import json
from pathlib import Path

from .models import FinancialProfile

_PROFILES_PATH = Path(__file__).resolve().parent.parent / "profiles.json"

with open(_PROFILES_PATH, encoding="utf-8") as f:
    # this willl contain all the data 
    PROFILES: list[FinancialProfile] = [FinancialProfile(**entry) for entry in json.load(f)]


def get_profile(customer_id: str) -> FinancialProfile | None:
    return next((p for p in PROFILES if p.customer_id == customer_id), None)


# Average national APR by debt type, 
# in percent — what risk_agent's tool looks up.
INTEREST_RATE_BENCHMARKS: dict[str, float] = {
    "credit_card": 21.5,
    "auto_loan": 7.2,
    "student_loan": 5.5,
    "mortgage": 6.8,
    "personal_loan": 11.0,
}

# Recommended savings rate (% of monthly income) by income bracket — budget_agent's tool.
SAVINGS_RATE_BY_INCOME_BRACKET: list[tuple[float, float]] = [
    (4000, 10.0),   # up to $4,000/mo -> 10%
    (8000, 15.0),   # up to $8,000/mo -> 15%
    (float("inf"), 20.0),  # above that -> 20%
]

# Recommended emergency-fund length (months of expenses) by number of dependents.
EMERGENCY_FUND_MONTHS_BY_DEPENDENTS: list[tuple[int, int]] = [
    (0, 3),
    (2, 6),
    (999, 9),
]
