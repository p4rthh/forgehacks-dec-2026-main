"""Code first, then tools and the model: the guard both agents run behind (#68).

See README.md in this folder for the rules, what proves each one and what is not covered.
"""

from agent_guard.checks import check_shape, matches_schema, strict_json
from agent_guard.guard import (
    CASE_BRIEF, CHECK_AGENT, Code, Dropped, Guard, Policy, Refused, Sealed, bounded,
)
from agent_guard.text import clean_text, looks_like_instruction, mixed_scripts, plain_text

__all__ = [
    "CASE_BRIEF", "CHECK_AGENT", "Code", "Dropped", "Guard", "Policy", "Refused", "Sealed", "bounded",
    "check_shape", "matches_schema", "strict_json",
    "clean_text", "looks_like_instruction", "mixed_scripts", "plain_text",
]
