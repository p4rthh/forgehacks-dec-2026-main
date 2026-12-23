"""Shape checks for JSON that comes in, and for the arguments of a tool (rules 1 and 7)."""

from __future__ import annotations

import json
import math
from typing import Any


def _no_duplicates(pairs: list) -> dict:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("duplicate key")
    return found


def _refuse(_: str) -> None:
    raise ValueError("not a finite number")


def _finite(token: str) -> float:
    number = float(token)
    if not math.isfinite(number):
        raise ValueError("not a finite number")
    return number


def strict_json(text: str) -> Any:
    """JSON with no duplicate keys, NaN or Infinity. Raises ValueError."""
    try:
        return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_refuse, parse_float=_finite)
    except RecursionError:
        raise ValueError("too deeply nested") from None


def check_shape(
    value: Any, *, depth: int = 8, items: int = 200, chars: int = 10_000, number: float = 1e12,
) -> None:
    """Refuse anything too deep, too long, too large or not JSON. Raises ValueError."""
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        if not -number <= value <= number:  # also refuses NaN and Infinity
            raise ValueError("number out of bounds")
    elif isinstance(value, str):
        if len(value) > chars:
            raise ValueError("text too long")
    elif isinstance(value, (dict, list)):
        if depth <= 0 or len(value) > items:
            raise ValueError("too deep or too many items")
        if isinstance(value, dict) and not all(isinstance(k, str) and len(k) <= 100 for k in value):
            raise ValueError("a key is not valid")
        for item in value.values() if isinstance(value, dict) else value:
            check_shape(item, depth=depth - 1, items=items, chars=chars, number=number)
    else:
        raise ValueError("not a JSON value")


_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    # True is not a number.
    "integer": lambda v: type(v) is int,
    "number": lambda v: type(v) is int or (type(v) is float and math.isfinite(v)),
    "null": lambda v: v is None,
}


def matches_schema(value: Any, schema: dict) -> bool:
    """Exactly the schema: no missing, extra or wrong-type value.

    An object takes no property the schema does not name, whether or not the
    schema says so.
    """
    kinds = schema.get("type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    if not any(kind in _TYPES and _TYPES[kind](value) for kind in kinds):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        return (
            set(schema.get("required", ())) <= set(value) <= set(properties)
            and all(matches_schema(item, properties[key]) for key, item in value.items())
        )
    if isinstance(value, list) and "items" in schema:
        return all(matches_schema(item, schema["items"]) for item in value)
    return True
