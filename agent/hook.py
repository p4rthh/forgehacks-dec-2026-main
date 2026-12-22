"""What the check service calls after the two normal readings."""

from __future__ import annotations

import json
from pathlib import Path
from time import monotonic
from typing import Any, Callable, Protocol

from agent import config
from agent.capture import Readings
from agent.resolver import Agent, AgentDocument, eligible
from reader.promise import clean_chat_noise

DEMO_TRACE = Path(__file__).resolve().parent / "demo_trace.json"
Result = tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]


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
        """Return both readings, possibly with more facts read, and the trace."""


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
        unchanged: Result = (promise_reading, contract_reading, [])
        try:
            budget = config.TIME_BUDGET_SECONDS
            if deadline is not None:
                budget = min(budget, deadline - monotonic() - config.RESPONSE_RESERVE_SECONDS)
            if budget < config.MIN_CALL_SECONDS:
                return unchanged
            promise = AgentDocument("promise", promise_reading, promise_readings)
            if promise_file is not None:
                promise.contents, promise.extension = promise_file
            else:
                promise.text = clean_chat_noise(promise_text or "")
            contract = AgentDocument("contract", contract_reading, contract_readings, *contract_file)
            if not eligible(promise) and not eligible(contract):
                return unchanged
            (new_promise, new_contract), trace = build_agent().resolve([promise, contract], budget)
            return new_promise, new_contract, trace
        except Exception:
            # The normal result is always better than a failed check.
            return unchanged

    return run


def demo_hook(path: Path = DEMO_TRACE) -> AgentHook:
    """Fixture mode: one invented trace, no provider calls and no changed facts."""

    def run(
        *, promise_reading: dict[str, Any], contract_reading: dict[str, Any], **_: Any,
    ) -> Result:
        record = json.loads(path.read_text(encoding="utf-8"))
        trace = record["trace"] if record.get("invented") is True else []
        return promise_reading, contract_reading, trace

    return run
