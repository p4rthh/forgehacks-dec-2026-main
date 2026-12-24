"""The one way from this agent to a model, behind the shared guard (agent_guard/).

Every model call goes through `send`, which asks `may_call`, and every reply from
a reading model passes `reply_ok` before anything is taken from it. No document
text is sent as text: a read carries pictures of pages or it is refused.

`may_call` refuses by default. **A real upload reaches no model at all**: only
code that knows its documents are invented (agent/evaluate.py) gets a model. Even
then document content goes only to the two models that made the two readings, and
a planner call may hold nothing but the fixed words and numbers code puts in it.
The model clients send only the request `send` is passing on at that moment.

The checks here and the guard's both apply, so the stricter one wins. The guard
also flags instructions written for an AI, counts the calls and keeps the run
record with rule numbers.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
import json
import math
import re
from typing import Any

from agent import config, prompts
from agent_guard import CHECK_AGENT, Guard
from reader.schema import ALL_FACT_NAMES
from reader.verifier import NUMERIC_FACTS

MAX_ANSWER_CHARS = 50_000
MAX_ARGUMENT_CHARS = 2_000
FIELD_LIMITS = {"value": 300, "unit": 40, "source_text": 2_000}
FIELDS = {"fact", "status", "value", "unit", "source_text", "page", "from_header", "conditional_only"}


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def _no_constant(_: str) -> None:
    raise ValueError("not a number")


def _finite(text: str) -> float:
    # A number too big to hold becomes infinity without ever being written as one.
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("not a number")
    return value


STRICT = {"object_pairs_hook": _no_duplicates, "parse_constant": _no_constant, "parse_float": _finite}


def strict_json(text: str) -> Any:
    """The first JSON object in `text`, refusing duplicate keys, NaN and Infinity."""
    decoder = json.JSONDecoder(**STRICT)
    start = text.find("{")
    if start == -1:
        raise ValueError("no object")
    return decoder.raw_decode(text, idx=start)[0]


def strict_arguments(text: str) -> dict[str, Any]:
    """A tool call's arguments: one short JSON object and nothing else."""
    if len(text) > MAX_ARGUMENT_CHARS:
        raise ValueError("arguments too long")
    value = json.loads(text, **STRICT)
    if not isinstance(value, dict):
        raise ValueError("not an object")
    return value


# Providers the agent has a client for.
PROVIDERS = ("adaption", "gemini")
Pair = tuple[str, str]  # provider, model id
# It goes into a request address, so no "..", "?", "#" or space.
MODEL_ID = re.compile(r"(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)?")
# The largest page number a planner call may give.
MAX_PAGES = 100


def _guard(pairs: frozenset[Pair] = frozenset()) -> Guard:
    return Guard(CHECK_AGENT, readers=tuple(sorted(f"{provider}:{model_id}" for provider, model_id in pairs)))


@dataclass(frozen=True)
class Upload:
    """What code knows about one document: who read it, and whether it is invented."""

    readers: frozenset[Pair]  # empty when either reader is not known: nothing is sent
    invented: bool = False
    guard: Guard = field(default_factory=_guard, compare=False, repr=False)  # one per document


def upload_of(reading: dict[str, Any], *, invented: bool = False) -> Upload:
    """A document is real unless the calling code passes exactly True.

    The reading is only asked who read it, so nothing in it can make it invented.
    """
    pairs = set()
    for key in ("model_a", "model_b"):
        name = reading.get(key)
        provider, _, model_id = name.partition(":") if isinstance(name, str) else ("", "", "")
        if provider not in PROVIDERS or not MODEL_ID.fullmatch(model_id) or config.company_of(model_id) is None:
            return Upload(frozenset())
        pairs.add((provider, model_id))
    readers = frozenset(pairs)
    return Upload(readers, invented=invented is True, guard=_guard(readers))


@dataclass(frozen=True)
class Read:
    """Ask a model to read document content."""

    prompt: str
    images: tuple[bytes, ...]
    text: str | None


@dataclass(frozen=True)
class Plan:
    """Ask the planner to choose tools. It has no place for an image or document text."""

    system: str
    user: str
    tools: list[dict[str, Any]]


def _only(value: Any, words: frozenset[str], key: str = "") -> bool:
    """True when every string in `value`, keys included, is one of `words`.

    A number, a yes or no and an empty value may stand only under the keys code uses them for.
    """
    if isinstance(value, dict):
        return all(name in words and _only(item, words, name) for name, item in value.items())
    if isinstance(value, list):
        return all(_only(item, words) for item in value)
    if isinstance(value, str):
        return value in words
    if value is None:
        return key in ("page", "supported_readings_agree")
    if isinstance(value, bool):
        return key in ("supported_readings_agree", "additionalProperties")
    return isinstance(value, int) and key in ("page", "pages_in_document") and 0 <= value <= MAX_PAGES


def _planner_ok(plan: Plan) -> bool:
    if plan.system != prompts.PLANNER_SYSTEM:
        return False
    try:
        payload = json.loads(plan.user, **STRICT)
        return (
            isinstance(payload, dict) and _only(payload, prompts.PLANNER_WORDS)
            and _only(plan.tools, prompts.tool_words())
        )
    except (TypeError, ValueError, RecursionError):
        return False


def may_call(model: Any, request: Any, upload: Upload | None) -> bool:
    """Whether this model may be sent this request. Anything not listed here is refused.

    A yes counts toward the guard's limit on calls, so ask once for each call.
    """
    if not isinstance(upload, Upload):
        return False
    pair = (model.provider, model.model_id)
    listed = bool(upload.readers) and upload.invented is True and (
        pair in upload.readers and request.text is None if isinstance(request, Read)
        else isinstance(request, Plan) and pair == config.PLANNER and _planner_ok(request)
    )
    if not listed:
        upload.guard.refuse("model_call", 21)
        return False
    return upload.guard.may_call(f"{model.provider}:{model.model_id}")


class Refused(Exception):
    """`may_call` said no. Nothing was sent."""


# The call `send` is making on this thread. A new thread starts with none.
_passed: ContextVar[tuple[str, str, tuple] | None] = ContextVar("samedeal_passed", default=None)


def _own(request: Any) -> Any:
    """A private copy, so that what is checked is what is sent, whatever the caller does meanwhile."""
    if isinstance(request, Read):
        return Read(request.prompt, tuple(bytes(image) for image in request.images), request.text)
    if isinstance(request, Plan):
        return Plan(request.system, request.user, json.loads(json.dumps(request.tools)))
    return request


def _copy(request: Read | Plan) -> tuple:
    """What was checked, copied, so that changing the request afterwards is seen."""
    if isinstance(request, Read):
        return ("read", request.prompt, tuple(bytes(image) for image in request.images), request.text)
    return ("plan", request.system, request.user, json.dumps(request.tools, sort_keys=True))


def send(model: Any, request: Read | Plan, upload: Upload | None, timeout: float) -> Any:
    """The one way to call a model."""
    request = _own(request)
    if not may_call(model, request, upload):
        raise Refused("not allowed")
    token = _passed.set((model.provider, model.model_id, _copy(request)))
    try:
        if isinstance(request, Read):
            return model.complete_json(request.prompt, images=request.images, text=request.text, timeout=timeout)
        return model.choose_tools(request.system, request.user, request.tools, timeout=timeout)
    finally:
        _passed.reset(token)


def passed(model: Any, request: Read | Plan) -> bool:
    """For the model clients: is this exactly what `send` is passing to this model now?"""
    return holds(model) and _passed.get()[2] == _copy(request)


def holds(model: Any) -> bool:
    """Whether `send` is calling this model now."""
    now = _passed.get()
    return now is not None and now[:2] == (model.provider, model.model_id)


def reply_ok(answer: str, upload: Upload) -> bool:
    """False when a reading model's reply must be thrown away whole."""
    if not upload.guard.reply_ok(answer):
        return False
    if _fields_ok(answer):
        return True
    upload.guard.refuse("reply", 1)
    return False


def _fields_ok(answer: str) -> bool:
    """This agent's own checks on the facts in a reply."""
    if len(answer) > MAX_ANSWER_CHARS:
        return False
    try:
        data = strict_json(answer)
        facts = data.get("facts", data)
        if isinstance(facts, list):
            entries = [(entry.get("fact"), entry) for entry in facts if isinstance(entry, dict)]
        else:
            entries = [(name, entry) for name, entry in facts.items() if name in ALL_FACT_NAMES]
        for name, entry in entries:
            if not isinstance(entry, dict):
                continue
            number_as_bool = isinstance(entry.get("page"), bool) or (
                name in NUMERIC_FACTS and isinstance(entry.get("value"), bool)
            )
            if set(entry) - FIELDS or number_as_bool:
                return False
            for key, limit in FIELD_LIMITS.items():
                if isinstance(entry.get(key), str) and len(entry[key]) > limit:
                    return False
    except (ValueError, AttributeError, RecursionError):
        return False
    return True
