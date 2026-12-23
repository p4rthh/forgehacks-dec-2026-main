"""Which cases code itself knows to be invented (rule 21).

The list is the fingerprints of the six cases in ``case_agent/samples.py``, each
with and without its recruiter. It lives here so that no request, document or
model can add to it, and ``test_guard.py`` fails when the samples change and it
does not. Unless a case is on it, the case counts as real.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

FINGERPRINTS: frozenset[str] = frozenset({
    "c9d4cffa33b048232a1a9336aec1afddd050ecf644a6606c9f8709a246bf9c0e",  # 101
    "f77f5393256a7cba300c684331271e34100fa5cc43364b132d924a587ea1fc90",  # 101 without recruiter
    "b7bea86757224b924d43c8b22038681f6a0a5b53d167efd63860e81eab7b72df",  # 102
    "8da051d6b0dc09f5eff0d9ac201c550dfa81710a09df03866658e8dfb15750da",  # 102 without recruiter
    "3e91c7df5c455ba7513500c90ee016e0c24ab5f4ae69d66f38b34c3497c69c2c",  # 103
    "c1b06cbbc82c33baa3191d4e49b1991bb8e97b752e031ce912f4e7c71f4c722d",  # 104
    "1e3fe05661a11516b569fcb2af733689cdcd640b14a5445c38421feca981d8f4",  # 105
    "6343a3fdaaf87f51eaf4d8fcec721ed95672480101d13c8747d402be01aeba06",  # 106
    "b384d2c784c2ae609d987073fcf790db5cf8cda250269fb4dd51ea2e9a73477a",  # 106 without recruiter
})


def _canonical(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _canonical(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_canonical(item) for item in value]
    # 1800 and 1800.0 are the same pay.
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def fingerprint(case: dict) -> str:
    text = json.dumps(_canonical(case), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def all_invented(cases: list[dict]) -> bool:
    """True only when every one of these checked cases is a stored invented one."""
    return bool(cases) and all(fingerprint(case) in FINGERPRINTS for case in cases)
