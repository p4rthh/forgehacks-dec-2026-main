"""The one way into a model or a tool, and the one way out, for both agents (#68).

Plain code, standard library only. It calls no model and no network itself: it is
handed the call to make and decides whether it happens, with what, and what is
taken from the answer. Anything not on a list is refused.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from threading import BoundedSemaphore, Lock, Thread
import time
from typing import Any, Callable

from agent_guard import invented
from agent_guard.checks import check_shape, matches_schema, strict_json
from agent_guard.text import clean_text, looks_like_instruction

# Who trained a model, not who serves it: Adaption serves several companies.
_COMPANIES = (
    ("gemini", "google"), ("gemma", "google"), ("qwen", "alibaba"), ("glm", "zhipu"),
    ("deepseek", "deepseek"), ("claude", "anthropic"), ("gpt", "openai"),
)


@dataclass(frozen=True)
class Policy:
    """The limits of one agent. Code sets them; a request, document or model cannot."""

    agent: str
    tools: frozenset[str]
    # Which models a case that is not known to be invented may reach.
    real_input: str  # "no_model" or "reader_companies"
    max_steps: int
    max_model_calls: int
    max_refused: int = 3  # then the model is dropped and code finishes
    max_repeats: int = 2  # identical calls
    max_reply_chars: int = 20_000
    max_argument_chars: int = 2_000
    max_conversation_chars: int = 300_000
    max_document_chars: int = 8_000
    max_runs: int = 4  # at once, in this process


CASE_BRIEF = Policy(
    "case_brief",
    frozenset({"read_fact", "read_warning", "list_related_cases", "compare_cases", "look_up_source",
               "write_section", "finish"}),
    real_input="no_model", max_steps=60, max_model_calls=80,  # model turns and hosted searches
    max_reply_chars=40_000, max_argument_chars=20_000,  # one write_section call can hold a whole section
)
CHECK_AGENT = Policy(
    "check_agent",
    frozenset({"reread_line", "try_another_model", "ask_for_new_photo", "stay_cannot_verify"}),
    real_input="reader_companies", max_steps=48, max_model_calls=40,
    max_reply_chars=50_000, max_argument_chars=2_000,
)
_RUNS = {policy.agent: BoundedSemaphore(policy.max_runs) for policy in (CASE_BRIEF, CHECK_AGENT)}


class Code(str):
    """Text written in this repository. Only this may be an instruction to a model (rule 3).

    Never wrap anything that came from a case, a document or a model.
    """


class Sealed:
    """A model or search call that only the guard can make."""

    def __init__(self, call: Callable[..., Any]) -> None:
        self.__call = call

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("a model is called only through agent_guard")

    def _open(self) -> Callable[..., Any]:
        return self.__call


class Dropped(Exception):
    """The model is not asked again: code finishes."""


class Refused(Exception):
    def __init__(self, rule: int) -> None:
        super().__init__(f"refused by rule {rule}")
        self.rule = rule


def bounded(call: Callable[..., Any], seconds: float, *args: Any) -> Any:
    """Run a call and stop waiting after `seconds`. A socket timeout alone does not bound it."""
    box: dict = {}

    def target() -> None:
        try:
            box["value"] = call(*args)
        except Exception as error:  # handed to the caller below
            box["error"] = error

    thread = Thread(target=target, daemon=True)
    thread.start()
    thread.join(max(seconds, 0))
    if thread.is_alive():
        raise TimeoutError("the call did not finish in time")
    if "error" in box:
        raise box["error"]
    return box["value"]


def _company(model: str) -> tuple[str, str | None]:
    provider, _, model_id = model.partition(":")
    name = model_id.strip().lower().rsplit("/", 1)[-1]
    company = next((who for prefix, who in _COMPANIES if name.startswith(prefix)), None)
    return provider.strip().lower(), company


class Guard:
    """One run of one agent. Make a new one for every case or check."""

    def __init__(
        self, policy: Policy, *, readers: tuple[str, ...] = (), cases: list[dict] | None = None,
        words: Callable[[str], bool] = lambda text: False,
    ) -> None:
        """`readers` are the "provider:model" that already read this upload. `cases` are the
        checked cases of this run. `words` says which data strings may be sent to the model."""
        self.policy = policy
        self._readers = [_company(model) for model in readers]
        self._invented = invented.all_invented(cases or [])
        self._words = words
        self._messages: list[dict] = []
        self._steps: list[dict] = []
        self._seen: dict[tuple[str, str], int] = {}
        self._lock = Lock()
        self.model_calls = 0
        self.refused = 0
        self.finished = False

    # ---- the record (rule 22) ----------------------------------------------

    def _note(self, step: str, rule: int | None) -> None:
        with self._lock:
            self.refused += rule is not None
            if len(self._steps) < 100:
                self._steps.append({"step": step, "allowed": rule is None, "rule": rule})

    def refuse(self, step: str, rule: int) -> None:
        """Count something a caller's own check refused."""
        self._note(self._name(step), rule)

    def _name(self, step: str) -> str:
        # Never text from a model: a name on a list, or "unknown".
        known = self.policy.tools | {"model_call", "document_text", "reply", "output_item", "tool_result"}
        return step if step in known else "unknown"

    @property
    def dropped(self) -> bool:
        return self.refused >= self.policy.max_refused

    def record(self) -> dict:
        """What was allowed and refused, and by which rule. Codes only."""
        with self._lock:
            return {
                "version": 1, "agent": self.policy.agent, "model_calls": self.model_calls,
                "refused": self.refused, "dropped": self.refused >= self.policy.max_refused,
                "steps": [dict(step) for step in self._steps],
            }

    # ---- may a model be reached (rules 18 and 21) ----------------------------

    def model_allowed(self, model: str = "") -> bool:
        """Unless code knows the input is invented, it counts as real."""
        if self._invented:
            return True
        if self.policy.real_input != "reader_companies":
            return False
        provider, company = _company(model)
        return company is not None and (provider, company) in self._readers

    def may_call(self, model: str) -> bool:
        """Ask before each model call. A yes counts toward the run's limit."""
        if not self.model_allowed(model):
            self._note("model_call", 21)
            return False
        with self._lock:
            over = self.model_calls >= self.policy.max_model_calls
            self.model_calls += not over
        self._note("model_call", 18 if over else None)
        return not over

    def run_slot(self) -> "_Slot":
        """One of the runs that may go on at once; false when there is none free (rule 18)."""
        return _Slot(_RUNS[self.policy.agent])

    # ---- what a model is sent (rules 2 to 6, 12) -----------------------------

    def document_data(self, text: str) -> str | None:
        """Document text as a JSON data field, or None to send nothing."""
        cleaned = clean_text(text)
        if len(cleaned) > self.policy.max_document_chars:
            self._note("document_text", 5)
            return None
        if looks_like_instruction(text):
            self._note("document_text", 6)
            return None
        self._note("document_text", None)
        return json.dumps({"document_text": cleaned}, ensure_ascii=False)

    def _sendable(self, value: Any) -> bool:
        if value is None or isinstance(value, (bool, int, float, Code)):
            return True
        if isinstance(value, str):
            return self._words(value)
        if isinstance(value, list):
            return all(self._sendable(item) for item in value)
        if isinstance(value, dict):
            return all(isinstance(k, str) and re.fullmatch(r"[a-z_]{1,40}", k) and self._sendable(v)
                       for k, v in value.items())
        return False

    def _kept(self, value: Any) -> Any:
        """A model's own arguments with every string that is not on the list left out."""
        if isinstance(value, dict):
            kept = {k: self._kept(v) for k, v in value.items()}
            return {k: v for k, v in kept.items() if self._sendable({k: v})}
        if isinstance(value, list):
            return [v for v in map(self._kept, value) if self._sendable(v)]
        return value

    def _data(self, value: Any) -> str:
        if not self._sendable(value):
            self._note("tool_result", 4)
            raise Refused(4)
        return json.dumps(value, ensure_ascii=False, allow_nan=False)

    def instruct(self, text: Code, *, system: bool = False) -> None:
        if not isinstance(text, Code):
            self._note("unknown", 3)
            raise Refused(3)
        self._messages.append({"role": "system" if system else "user", "content": str(text)})

    def offer(self, data: Any) -> None:
        """Data for the model to work on. Every string in it must be code's or on the list."""
        self._messages.append({"role": "user", "content": self._data(data)})

    def answer(self, call_id: str, result: Any) -> None:
        """A tool's result, checked like any other input before the model sees it."""
        try:
            content = self._data(result)
        except Refused:
            content = json.dumps({"error": "refused"})
        self._messages.append({"role": "tool", "tool_call_id": call_id, "content": content})

    # ---- asking the model (rules 11, 18) -------------------------------------

    def ask(self, model: Callable, tools: list[dict], timeout: float, name: str = "") -> list[dict]:
        """One model turn. Returns its tool calls as {"id", "name", "arguments"}.

        Text beside the calls is thrown away, the call ids are replaced, and
        only arguments that pass the list are put back into the conversation.
        """
        if self.dropped:
            raise Dropped
        if sum(len(json.dumps(m)) for m in self._messages) > self.policy.max_conversation_chars:
            self._note("model_call", 18)
            raise Refused(18)
        if not self.may_call(name):
            raise Refused(18 if self.model_allowed(name) else 21)
        call = model._open() if isinstance(model, Sealed) else model
        reply = bounded(call, timeout, [dict(m) for m in self._messages], tools)
        requested = (reply.get("tool_calls") or []) if isinstance(reply, dict) else None
        if not isinstance(requested, list):
            self._note("reply", 1)
            raise ValueError("the reply holds no list of tool calls")
        content = reply.get("content")
        try:  # the whole of every call counts, not only its arguments
            size = len(json.dumps(requested, ensure_ascii=False))
        except (TypeError, ValueError, RecursionError):
            self._note("reply", 1)
            raise Refused(1) from None
        size += len(content) if isinstance(content, str) else 0
        if size > self.policy.max_reply_chars or len(requested) > self.policy.max_steps:
            self._note("reply", 18)
            raise Refused(18)

        calls, echoed = [], []
        for number, item in enumerate(requested, 1):
            function = item.get("function") if isinstance(item, dict) else None
            if not isinstance(function, dict):
                self._note("unknown", 7)
                continue
            tool = function.get("name")
            tool = tool if isinstance(tool, str) and tool in self.policy.tools else None
            text = function.get("arguments") or "{}"
            arguments = None
            if isinstance(text, str) and len(text) <= self.policy.max_argument_chars:
                try:
                    arguments = strict_json(text)
                    check_shape(arguments)
                except ValueError:
                    arguments = None
            call_id = f"call_{self.model_calls}_{number}"
            calls.append({"id": call_id, "name": tool, "arguments": arguments})
            kept = self._kept(arguments) if isinstance(arguments, dict) else {}
            echoed.append({"id": call_id, "type": "function", "function": {
                "name": tool or "unknown", "arguments": json.dumps(kept, ensure_ascii=False)}})
        self._messages.append({"role": "assistant", "content": "", **({"tool_calls": echoed} if echoed else {})})
        return calls

    # ---- what a model may ask for (rules 7, 9, 10) ---------------------------

    def step(self, name: str | None, arguments: object, tools: list[dict]) -> dict | None:
        """The checked arguments of a call that may run now, or None."""
        if self.finished:
            return self._refused(name, 9)
        schema = next((t["function"]["parameters"] for t in tools if t["function"]["name"] == name), None)
        if name not in self.policy.tools or schema is None:
            return self._refused(name, 7)
        if not isinstance(arguments, dict) or not matches_schema(arguments, schema):
            return self._refused(name, 7)
        key = (name, json.dumps(arguments, sort_keys=True, ensure_ascii=False))
        self._seen[key] = self._seen.get(key, 0) + 1
        if self._seen[key] > self.policy.max_repeats:
            return self._refused(name, 9)
        self._note(name, None)
        self.finished = name == "finish"
        return arguments

    def _refused(self, name: str | None, rule: int) -> None:
        self._note(self._name(name or ""), rule)
        return None

    def search(self, search: Callable, query: str, seconds: float, name: str = "") -> list[str]:
        """A hosted search is a model request too, under the same rules."""
        if not self.may_call(name):
            raise Refused(18 if self.model_allowed(name) else 21)
        call = search._open() if isinstance(search, Sealed) else search
        return bounded(call, seconds, query)

    # ---- a reply from a reading model (rules 1, 12) --------------------------

    def reply_ok(self, answer: str) -> bool:
        """False when a whole reply must be thrown away: too long or not strict JSON."""
        ok = isinstance(answer, str) and len(answer) <= self.policy.max_reply_chars
        if ok:
            start = answer.find("{")
            try:
                if start < 0:
                    raise ValueError("no object")
                decoder = json.JSONDecoder(object_pairs_hook=_pairs, parse_constant=_constant, parse_float=_float)
                check_shape(decoder.raw_decode(answer, idx=start)[0], chars=self.policy.max_reply_chars)
            except (ValueError, RecursionError):
                ok = False
        self._note("reply", None if ok else 1)
        return ok


class _Slot:
    def __init__(self, places: BoundedSemaphore) -> None:
        self._places = places
        self.held = False

    def __enter__(self) -> bool:
        self.held = self._places.acquire(blocking=False)
        return self.held

    def __exit__(self, *_: object) -> None:
        if self.held:
            self._places.release()


def _pairs(pairs: list) -> dict:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("duplicate key")
    return found


def _constant(_: str) -> None:
    raise ValueError("not a finite number")


def _float(token: str) -> float:
    number = float(token)
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError("not a finite number")
    return number
