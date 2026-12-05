"""Zero-server demo: runs the full delegated multi-agent 
pipeline on four contrasting profiles
and prints each AdvisorReport. Run with:

    python demo.py

Use this if you just want to see the multi-agent delegation work end to end without starting
the FastAPI service first.
"""

import asyncio

from financial_advisor.advisor import get_advice
from financial_advisor.config import configure_logfire
from financial_advisor.data import get_profile

# Four deliberately different situations from the 15-profile dataset:
# FA-005 - deep debt, single income, 3 dependents (should come back high risk)
# FA-002 - high income, no card debt, already saves 20% (should come back low risk)
# FA-003 - zero debt but zero emergency fund (a different kind of risk than "too much debt")
# FA-013 - debt payments over a third of income (should come back high risk, different profile shape than FA-005)
# DEMO_CUSTOMER_IDS = ["FA-005", "FA-002", "FA-003", "FA-013"]


DEMO_CUSTOMER_IDS = ["FA-005"]

async def main() -> None:
    logfire_enabled = configure_logfire()
    print(f"Logfire tracing: {'ON' if logfire_enabled else 'OFF (set LOGFIRE_API_KEY in .env to enable)'}\n")

    for customer_id in DEMO_CUSTOMER_IDS:
        profile = get_profile(customer_id)
        print(f"--- {profile.name} ({customer_id}) ---")
        report = await get_advice(profile)
        print(f"Risk level:            {report.risk.risk_level} (score {report.risk.risk_score})")
        print(f"Risk factors:          {', '.join(report.risk.risk_factors)}")
        print(f"Monthly savings target: ${report.budget.monthly_savings_target:,.2f} "
              f"({report.budget.recommended_savings_rate_pct:.0f}% of income)")
        print(f"Emergency fund target:  {report.emergency_fund.target_months_of_expenses} months "
              f"(${report.emergency_fund.target_amount:,.2f}, "
              f"{report.emergency_fund.current_progress_pct:.0f}% funded already)")
        print(f"Summary: {report.summary}\n")



if __name__ == "__main__":
    asyncio.run(main())