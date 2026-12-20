"""Compose verified readings, deterministic comparison and invented local cases."""

from uuid import uuid4

from api.cases import CaseStore
from api.formats import CaseRecord, CheckResult, DocumentReading, Documents
from engine.compare import compare
from engine.corridor_rules import corridor_rule_flags
from engine.recruiter import compare_recruiter_facts
from engine.warnings import warning_signs


def check_readings(
    promise: DocumentReading, contract: DocumentReading, documents: Documents, *, invented: bool,
) -> CheckResult:
    facts = compare(promise, contract)
    result: CheckResult = {
        "id": uuid4().hex,
        "invented": invented,
        "documents": documents,
        "facts": facts,
        "warnings": warning_signs(facts),
        "rule_flags": corridor_rule_flags(facts, promise=promise, contract=contract),
    }
    recruiter = compare_recruiter_facts(promise, contract)
    if recruiter is not None:
        result["recruiter_facts"] = recruiter
    return result


def create_case(
    result: CheckResult, store: CaseStore, *, worker_name: str, recruiter_name: str,
) -> CaseRecord:
    """Pass a synthetic comparison into the local support-group store."""
    return store.save(result, worker_name, recruiter_name)
