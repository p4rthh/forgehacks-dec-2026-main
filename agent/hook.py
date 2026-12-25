"""What the check service calls after the two normal readings."""

from __future__ import annotations

import json
from pathlib import Path
from time import monotonic
from typing import Any, Callable, Protocol

from agent import config, next_steps
from agent.capture import Readings
from agent.resolver import Agent, AgentDocument, eligible
from reader.promise import clean_chat_noise

DEMO_TRACE = Path(__file__).resolve().parent / "demo_trace.json"
# The two readings, the trace, and one next step for each fact still "Cannot verify".
Result = tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]


class AgentHook(Protocol):
    def __call__(
        self,
        *,
        promise_reading: dict[str, Any],
        contract_reading: dict[str, Any],
        promise_readings: Readings,
        contract_readings: Readings,
        promise_file: tuple[bytes, str] | None,
        promise_text: str | None,
        contract_file: tuple[bytes, str],
        deadline: float | None,
    ) -> Result:
        """Return both readings, possibly with more facts read, the trace and the next steps."""


def live_hook(build_agent: Callable[[], Agent] = Agent) -> AgentHook:
    def run(
        *,
        promise_reading: dict[str, Any],
        contract_reading: dict[str, Any],
        promise_readings: Readings,
        contract_readings: Readings,
        promise_file: tuple[bytes, str] | None,
        promise_text: str | None,
        contract_file: tuple[bytes, str],
        deadline: float | None,
    ) -> Result:
        readings = (promise_reading, contract_reading)
        try:
            promise = AgentDocument("promise", promise_reading, promise_readings)
            if promise_file is not None:
                promise.contents, promise.extension = promise_file
            else:
                promise.text = clean_chat_noise(promise_text or "")
            contract = AgentDocument("contract", contract_reading, contract_readings, *contract_file)
        except Exception:
            # The normal result is always better than a failed check.
            return (*readings, [], [])

        documents = [promise, contract]
        trace: list[dict[str, Any]] = []
        looked: dict = {}
        try:
            budget = config.TIME_BUDGET_SECONDS
            if deadline is not None:
                budget = min(budget, deadline - monotonic() - config.RESPONSE_RESERVE_SECONDS)
            if budget >= config.MIN_CALL_SECONDS and any(eligible(document) for document in documents):
                (new_promise, new_contract), trace = build_agent().resolve(documents, budget, looked)
                readings = (new_promise, new_contract)
        except Exception:
            trace, looked = [], {}
        try:
            # Code alone: given even when no model could be asked.
            steps = next_steps.build(documents, list(readings), looked)
        except Exception:
            steps = []
        return (*readings, trace, steps)

    return run


def demo_hook(path: Path = DEMO_TRACE) -> AgentHook:
    """Fixture mode: one invented trace and next step, and no provider calls.

    The invented contract has no disputed term, so the term the demo step is about
    is shown as "Cannot verify". Without the agent the demo result is unchanged.
    """

    def run(
        *, promise_reading: dict[str, Any], contract_reading: dict[str, Any], **_: Any,
    ) -> Result:
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("invented") is not True:
            return promise_reading, contract_reading, [], []
        steps = record["next_steps"]
        disputed = {item["fact"] for item in steps if item["document"] == "contract"}
        if any(fact["fact"] in disputed and fact["status"] != "cannot_verify" for fact in contract_reading["facts"]):
            contract_reading = {**contract_reading, "facts": [
                {**fact, "status": "cannot_verify", "value": None, "unit": None, "source_text": None,
                 "page": None, "reading_b": None} if fact["fact"] in disputed else fact
                for fact in contract_reading["facts"]
            ]}
        return promise_reading, contract_reading, record["trace"], steps

    return run
