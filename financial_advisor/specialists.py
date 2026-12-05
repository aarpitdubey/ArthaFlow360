"""The three specialist agents. 
Each has its own structured output AND, 
its own tool — so each specialist checks a real
benchmark instead of just reasoning over the numbers it was handed in the prompt.
"""
from pydantic_ai import Agent

from .config import model
from .data import (
    EMERGENCY_FUND_MONTHS_BY_DEPENDENTS,
    INTEREST_RATE_BENCHMARKS,
    SAVINGS_RATE_BY_INCOME_BRACKET,
)
from .models import BudgetPlan, EmergencyFundPlan, RiskAssessment

risk_agent = Agent(
    model,
    output_type=RiskAssessment,
    system_prompt=(
        """  
        "You are a financial risk assessment specialist. 
        Given someone's financial situation, "
        "use your get_interest_rate_benchmark tool to check whether 
        their debts carry an "
        "above-average or below-average APR before judging severity, 
        then assess their overall "
        "risk level and list the specific risk factors."
        """
        
    ),
)


@risk_agent.tool_plain
def get_interest_rate_benchmark(debt_type: str) -> float:
    """Look up the average national APR (percent) 
    for a debt type: credit_card, auto_loan,
    student_loan, mortgage, or personal_loan."""
    return INTEREST_RATE_BENCHMARKS.get(debt_type.lower().replace(" ", "_"), 10.0)


budget_agent = Agent(
    model,
    output_type=BudgetPlan,
    system_prompt=(
        
        """ 
        "You are a budget planning specialist. 
        Given someone's financial situation, use your "
        "get_recommended_savings_rate tool to find the 
        benchmark savings rate for their income "
        "level, then recommend a realistic monthly 
        savings target and the top 3 things they "
        "should do."
        """
    ),
)


@budget_agent.tool_plain
def get_recommended_savings_rate(monthly_income: float) -> float:
    """Look up the recommended savings rate (percent of monthly income) for a given income level."""
    for ceiling, rate in SAVINGS_RATE_BY_INCOME_BRACKET:
        if monthly_income <= ceiling:
            return rate
    return SAVINGS_RATE_BY_INCOME_BRACKET[-1][1]


savings_agent = Agent(
    model,
    output_type=EmergencyFundPlan,
    system_prompt=(
        """  
        "You are an emergency-fund planning specialist. 
        Given someone's financial situation, "
        "use your get_recommended_emergency_fund_months tool 
        to find how many months of expenses "
        "they should have saved based on their 
        number of dependents, then estimate a target "
        "dollar amount and how far their current savings 
        already get them there."
        """
    ),
)


@savings_agent.tool_plain
def get_recommended_emergency_fund_months(dependents: int) -> int:
    """Look up the recommended emergency fund length, in months of expenses, for a given number
    of dependents."""
    for ceiling, months in EMERGENCY_FUND_MONTHS_BY_DEPENDENTS:
        if dependents <= ceiling:
            return months
    return EMERGENCY_FUND_MONTHS_BY_DEPENDENTS[-1][1]
