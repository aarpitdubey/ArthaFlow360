"""Shared environment loading, EURI API model setup, and Logfire wiring for this project.

Every other module in this package imports `model` from here instead of building its own —
one place to change if the model name or endpoint ever needs updating.
"""

import os

from dotenv import load_dotenv
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

# load_dotenv() with no path walks up from this file's directory, so this finds
# your project's .env regardless of which directory you run a script from.
load_dotenv()

euri_api_key = (os.getenv("EURI_API_KEY") or "").strip()
if not euri_api_key.startswith("euri-"):
    raise RuntimeError(
        "EURI_API_KEY is missing or does not start with 'euri-'. "
        "Check your .env file in G:\\FDE\\projects\\FinancialAdvisor."
    )

EURI_BASE_URL = "https://api.euron.one/api/v1/euri"
EURI_API_KEY = os.getenv("EURI_API_KEY")
EURI_MODEL_NAME = os.getenv("EURI_MODEL", "euri-auto")

# Configure EURI's OpenAI-compatible provider and wrap the model for Pydantic AI
euri_provider = OpenAIProvider(
    base_url=EURI_BASE_URL,
    api_key=EURI_API_KEY,
)
model = OpenAIChatModel(EURI_MODEL_NAME, provider=euri_provider)


def configure_logfire() -> bool:
    """Enable Logfire tracing if a token/API key is set. Returns whether it was enabled.

    Optional, same graceful-skip pattern as before — the whole project still runs fine
    without it, you just don't get a trace dashboard.
    """
    logfire_token = (
        os.getenv("LOGFIRE_TOKEN") or os.getenv("LOGFIRE_API_KEY") or ""
    ).strip()
    if not logfire_token:
        return False

    import logfire

    logfire.configure(token=logfire_token)
    logfire.instrument_pydantic_ai()
    return True