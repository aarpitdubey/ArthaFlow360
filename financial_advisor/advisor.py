"""The orchestrator agent: pydantic-ai's documented 
"Agent Delegation" pattern — its tools call
the three specialist agents from specialists.py, 
then it combines their structured outputs into
one AdvisorReport. 
`usage=ctx.usage` on every delegated call is what keeps token/cost tracking
accurate across the whole chain, not just the top-level agent.
"""
from pydantic_ai import Agent, RunContext

from .config import model
from .models import AdvisorReport, BudgetPlan, EmergencyFundPlan, FinancialProfile, RiskAssessment
from .specialists import budget_agent, risk_agent, savings_agent

advisor_agent = Agent(
    model,
    output_type=AdvisorReport,
    system_prompt=(
        "You are a personal financial advisor. Use your assess_risk, plan_budget, and "
        "plan_emergency_fund tools to gather all three specialist analyses, then combine them "
        "into one friendly, combined recommendation. Always call all three tools before answering."
    ),
)


@advisor_agent.tool
async def assess_risk(ctx: RunContext[None], financial_situation: str) -> RiskAssessment:
    """Delegate to the risk assessment specialist agent."""
    result = await risk_agent.run(financial_situation, usage=ctx.usage)
    return result.output


@advisor_agent.tool
async def plan_budget(ctx: RunContext[None], financial_situation: str) -> BudgetPlan:
    """Delegate to the budget planning specialist agent."""
    result = await budget_agent.run(financial_situation, usage=ctx.usage)
    return result.output


@advisor_agent.tool
async def plan_emergency_fund(ctx: RunContext[None], financial_situation: str) -> EmergencyFundPlan:
    """Delegate to the emergency-fund planning specialist agent."""
    result = await savings_agent.run(financial_situation, usage=ctx.usage)
    return result.output


def _profile_to_situation_text(profile: FinancialProfile) -> str:
    other_debt = ""
    if profile.other_debt_type and profile.other_debt_amount:
        other_debt = (
            f" They also have ${profile.other_debt_amount:,.0f} in {profile.other_debt_type} "
            f"debt at {profile.other_debt_apr}% APR."
        )
    return (
        f"{profile.name} earns ${profile.monthly_income:,.0f}/month. They have "
        f"${profile.credit_card_debt:,.0f} in credit card debt at {profile.credit_card_apr}% APR, "
        f"${profile.monthly_debt_payments:,.0f}/month in total debt payments, "
        f"${profile.current_savings:,.0f} in current savings, and {profile.dependents} "
        f"dependent(s).{other_debt} Additional notes: {profile.notes}"
    )


async def get_advice(profile: FinancialProfile) -> AdvisorReport:
    """Run the full delegated pipeline for one financial profile and return the combined report."""
    situation = _profile_to_situation_text(profile)
    result = await advisor_agent.run(situation)
    report = result.output
    report.customer_id = profile.customer_id
    return report
