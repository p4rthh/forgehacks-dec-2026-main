"""Local, synthetic support-group case storage.

Call the store only behind the support-group access boundary. This milestone
keeps structured comparison metadata and discards document text before writing.
"""

import json
import math
import re
import sqlite3
import unicodedata
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from api.formats import (
    FACT_NAMES, CaseRecord, CaseSummary, CheckResult, ComparedFact, Fact, RecruiterMatch, WarningSign,
)
from engine.compare import FX_RATES, fee_payer, in_kind_benefits, normalized_job_title
from engine.warnings import INDICATOR_SOURCES


class CaseStore(Protocol):
    def save(self, result: CheckResult, worker_name: str, recruiter_name: str) -> CaseRecord: ...
    def get(self, case_id: str) -> CaseRecord | None: ...
    def summaries(self) -> list[CaseSummary]: ...


def _recruiter_key(name: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def _stored_fact(fact: Fact) -> Fact:
    value = fact["value"]
    if fact["status"] != "read":
        value = None
    elif fact["fact"] == "passport_kept_by_employer":
        value = value if isinstance(value, bool) else None
    elif fact["fact"] == "deductions_permitted":
        conditional = isinstance(value, str) and value.strip().casefold() == "conditional"
        value = "conditional" if conditional else value if isinstance(value, bool) else None
    elif fact["fact"] == "recruitment_fees_paid_by":
        value = fee_payer(fact)
    elif fact["fact"] == "job_title":
        title = normalized_job_title(fact)
        words = title.split() if title else []
        value = " ".join(words) if 1 <= len(words) <= 8 and all(word.isalpha() for word in words) else None
    elif fact["fact"] == "allowances" and in_kind_benefits(value):
        # Only the fixed benefit names are kept, so a saved case compares the same way again.
        value = "free " + " and ".join(sorted(in_kind_benefits(value)))
    elif type(value) not in (int, float) or (isinstance(value, float) and not math.isfinite(value)):
        value = None
    unit = fact["unit"]
    if unit is not None and fact["fact"] in ("basic_pay", "total_pay", "allowances"):
        money = re.fullmatch(r"([A-Za-z]{3})\s*(?:/|per\s+)(month|year)", unit, flags=re.IGNORECASE)
        if money is None or money[1].upper() not in FX_RATES:
            unit = None
        else:
            unit = f"{money[1].upper()}/{money[2].lower()}"
    elif unit is not None and not re.fullmatch(
        r"(?i)(?:"
        r"(?:working |off )?days?(?: off)?(?:/week| per week)?|"
        r"hours?(?:/(?:day|week)| per (?:day|week))?|months?|years?|weeks?|h/(?:day|week))",
        unit,
    ):
        unit = None
    return {
        "fact": fact["fact"], "status": fact["status"], "value": value, "unit": unit,
        "page": fact["page"], "source_text": None, "reading_a": None, "reading_b": None,
    }


def _for_storage(result: CheckResult) -> CheckResult:
    facts: list[ComparedFact] = []
    for item in result["facts"]:
        name, promise, contract = item["fact"], item["promise"], item["contract"]
        if name not in FACT_NAMES or promise["fact"] != name or contract["fact"] != name:
            continue
        entry: ComparedFact = {
            "fact": name, "status": item["status"],
            "promise": _stored_fact(promise), "contract": _stored_fact(contract),
        }
        if "change_direction" in item:
            entry["change_direction"] = item["change_direction"]
        if "currency_rounding" in item:
            rounding = item["currency_rounding"]
            entry["currency_rounding"] = {
                "rate_date": rounding["rate_date"],
                "allowance_percent": rounding["allowance_percent"],
                "change_percent": rounding["change_percent"],
            }
        facts.append(entry)
    warnings: list[WarningSign] = []
    for warning in result["warnings"]:
        name, indicator = warning["fact"], warning["indicator"]
        if name in FACT_NAMES and indicator in INDICATOR_SOURCES:
            warnings.append({"fact": name, "indicator": indicator,
                             "source": dict(INDICATOR_SOURCES[indicator])})
    documents = result["documents"]
    return {
        "id": result["id"], "invented": result["invented"],
        "documents": {
            "promise": {"language": documents["promise"]["language"], "text": ""},
            "contract": {"language": documents["contract"]["language"], "text": ""},
        },
        "facts": facts,
        "warnings": warnings,
    }


class SQLiteCaseStore:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS cases (
                    id TEXT PRIMARY KEY,
                    recruiter_key TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS recruiter_lookup ON cases(recruiter_key)")

    def save(self, result: CheckResult, worker_name: str, recruiter_name: str) -> CaseRecord:
        if result["invented"] is not True:
            raise ValueError("Local case storage accepts invented data only")
        key = _recruiter_key(recruiter_name)
        if not key or not worker_name.strip():
            raise ValueError("Worker and recruiter names are required")
        stored_result = _for_storage(result)
        record: CaseRecord = {
            "id": uuid4().hex,
            "invented": True,
            "workerName": worker_name.strip(),
            "openedOn": datetime.now(UTC).date().isoformat(),
            "status": "new",
            "changedCount": sum(row["status"] == "changed" for row in stored_result["facts"]),
            "warningCount": len(stored_result["warnings"]),
            "result": stored_result,
            "recruiter": {"recruiterName": recruiter_name.strip(), "matches": []},
        }
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO cases VALUES (?, ?, ?)",
                       (record["id"], key, json.dumps(record, ensure_ascii=False)))
        stored = self.get(record["id"])
        assert stored is not None
        return stored

    def get(self, case_id: str) -> CaseRecord | None:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT recruiter_key, payload FROM cases WHERE id = ?",
                             (case_id,)).fetchone()
            if row is None:
                return None
            key, payload = row
            record: CaseRecord = json.loads(payload)
            related = db.execute(
                "SELECT payload FROM cases WHERE recruiter_key = ? AND id != ? ORDER BY rowid DESC",
                (key, case_id),
            )
            matches: list[RecruiterMatch] = []
            for (match_payload,) in related:
                match: CaseRecord = json.loads(match_payload)
                matches.append({
                    "caseId": match["id"],
                    "openedOn": match["openedOn"],
                    "changedFacts": [item["fact"] for item in match["result"]["facts"]
                                     if item["status"] == "changed"],
                })
            record["recruiter"]["matches"] = matches
            return record

    def summaries(self) -> list[CaseSummary]:
        with closing(sqlite3.connect(self.path)) as db:
            records = db.execute("SELECT payload FROM cases ORDER BY rowid DESC")
            return [_summary(json.loads(payload)) for (payload,) in records]


def _summary(record: CaseRecord) -> CaseSummary:
    return {
        "id": record["id"], "invented": record["invented"],
        "workerName": record["workerName"], "openedOn": record["openedOn"],
        "status": record["status"], "changedCount": record["changedCount"],
        "warningCount": record["warningCount"],
    }
