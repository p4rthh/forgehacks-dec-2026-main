"""The one place for the agent's model names and hard limits."""

from __future__ import annotations

import os

ENABLE_ENV = "SAMEDEAL_AGENT"

# (provider, model id). "adaption" and "gemini" are the providers with keys.
PLANNER = ("adaption", "deepseek-v4.1-flash-1017")
# The first of these from a company that neither reader belongs to is the third model.
THIRD_MODELS = (
    ("adaption", "glm-5.3-flash"),
    ("adaption", "deepseek-v4.1-flash-1017"),
    ("adaption", "qwen3.5-397b"),
    ("gemini", "gemini-3.5-flash-lite"),
)

# Who trained a model, not who serves it: Adaption serves several companies.
_COMPANY_BY_PREFIX = (
    ("gemini", "google"),
    ("gemma", "google"),
    ("qwen", "alibaba"),  # includes qwen-SEA-LION, which is built on Qwen
    ("glm", "zhipu"),
    ("deepseek", "deepseek"),
    ("claude", "anthropic"),
    ("gpt", "openai"),
)

MAX_STEPS_PER_FACT = 4
MAX_STEPS_PER_DOCUMENT = 24
MAX_INVALID_REQUESTS = 2
# Refused steps in one check, both documents together, after which the planner is dropped.
MAX_REFUSED_STEPS = 3
# A backstop on cost: every model call of one check, whatever asked for it.
MAX_MODEL_CALLS = 40
# Total time for the agent in one check, shared by both documents. One page read
# by the second reader takes about 12 s, so this allows a few model steps.
TIME_BUDGET_SECONDS = 60.0
# Kept back from the API deadline so the normal result is always sent in time.
RESPONSE_RESERVE_SECONDS = 10.0
CALL_TIMEOUT_SECONDS = 35.0
MIN_CALL_SECONDS = 3.0
# Adaption allows 25 requests a minute on one account, shared by every model, so
# the planner is asked once per round for all open facts.
# Model calls in flight at once in one check, to stay under provider rate limits.
PARALLEL_CALLS = 4

# Adaption credits per million tokens (input, output), for estimates only.
CREDITS_PER_MILLION = {
    "qwen3.5-397b": (0.55, 3.50),
    "glm-5.3-flash": (0.15, 0.50),
    "deepseek-v4.1-flash-1017": (0.30, 1.20),
}


def enabled() -> bool:
    return os.environ.get(ENABLE_ENV) == "1"


def company_of(model_id: str) -> str | None:
    """Return the company behind a model, or None when we cannot tell."""
    name = model_id.strip().lower().rsplit("/", 1)[-1]
    for prefix, company in _COMPANY_BY_PREFIX:
        if name.startswith(prefix):
            return company
    return None
