"""The one place the shared guard (agent_guard/, issue 68) plugs into this agent.

Every model call passes `may_call`, every piece of document text sent as text
passes `document_data`, and every reply from a reading model passes `reply_ok`
before anything is taken from it.

What is here is only this agent's own checks on size and shape. Cleaning text,
flagging instructions written for an AI, keeping real cases away from models and
the run record with rule numbers belong to the shared guard and are not done.
"""

from __future__ import annotations

import json
import math
from typing import Any

from reader.schema import ALL_FACT_NAMES
from reader.verifier import NUMERIC_FACTS

MAX_ANSWER_CHARS = 50_000
MAX_ARGUMENT_CHARS = 2_000
# A longer pasted message is not sent at all: a cut one could lose the line that disagrees.
MAX_DOCUMENT_CHARS = 8_000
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


def may_call(provider: str) -> bool:
    """Whether a model may be called now. The shared guard decides here (rules 18 and 21)."""
    return True


def document_data(text: str) -> str | None:
    """Document text as a data field, never part of the instructions, or None to send nothing.

    The shared guard cleans the text and flags instructions here (rules 2 and 6).
    """
    if len(text) > MAX_DOCUMENT_CHARS:
        return None
    return json.dumps({"document_text": text}, ensure_ascii=False)


def reply_ok(answer: str) -> bool:
    """False when a reading model's reply must be thrown away whole."""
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
