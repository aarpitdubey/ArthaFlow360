"""Pydantic schemas shared across the request 
(FinancialProfile) and 
the three agents' outputs.

Everything here plugs into an Agent's `output_type` — the same "guaranteed shape, not prose"
contract this whole module has been teaching since Topic 2.
"""
import json
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator


class FinancialProfile(BaseModel):
    """One customer's financial situation — 
    the input to the whole advisor pipeline."""

    customer_id: str
    name: str
    monthly_income: float = Field(gt=0)
    monthly_debt_payments: float = Field(ge=0, 
                description="Total monthly payments across all debts")
    credit_card_debt: float = Field(ge=0)
    credit_card_apr: float = Field(ge=0)
    other_debt_type: Optional[str] = Field(default=None, 
                    description="e.g. auto_loan, student_loan, mortgage")
    other_debt_amount: float = Field(default=0, ge=0)
    other_debt_apr: float = Field(default=0, ge=0)
    current_savings: float = Field(ge=0)
    dependents: int = Field(ge=0)
    notes: str = ""


class RiskAssessment(BaseModel):
    risk_level: str = Field(description="'low', 'medium', or 'high'")
    risk_factors: list[str]
    risk_score: int = Field(ge=0, le=100)


class BudgetPlan(BaseModel):
    monthly_savings_target: float = Field(ge=0)
    recommended_savings_rate_pct: float = Field(ge=0, le=100)
    top_recommendations: list[str]


class EmergencyFundPlan(BaseModel):
    target_months_of_expenses: int = Field(ge=0)
    target_amount: float = Field(ge=0)
    current_progress_pct: float = Field(ge=0,              
        description="How much of the target current_savings already covers")
    
    

class AdvisorReport(BaseModel):
    """The orchestrator agent's final, 
    combined, validated recommendation."""

    customer_id: str
    summary: str = Field(description=""" One friendly paragraph 
            tying the three specialist findings together""")
    risk: RiskAssessment
    budget: BudgetPlan
    emergency_fund: EmergencyFundPlan

    @field_validator("risk", "budget", "emergency_fund", mode="before")
    @classmethod
    def _parse_json_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return json.loads(value)
        return value


