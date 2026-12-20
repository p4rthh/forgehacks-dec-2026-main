"""Rebuild web/src/lib/api/demo-data.json by running the real comparison engine.

The demo needs no running service, but nothing in it is hand-written output:
every status, direction, rounding note and warning below comes from
engine.compare, engine.warnings and api.cases. Only the invented readings
(what a reader would have extracted from the invented documents) are written
here. The first document pair and the basic pay lie come from api/samples.py.

Run from anywhere:  python3 web/scripts/build-demo-data.py
Check it is current: python3 web/scripts/build-demo-data.py --check
"""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from api import samples  # noqa: E402
from api.cases import SQLiteCaseStore  # noqa: E402
from api.checks import check_readings  # noqa: E402
from api.formats import DocumentReading, Fact  # noqa: E402

OUTPUT = ROOT / "web" / "src" / "lib" / "api" / "demo-data.json"
RECRUITER = "Example Overseas Agency"


def read(name, value, unit, quote, page=1):
    return {"fact": name, "status": "read", "value": value, "unit": unit,
            "source_text": quote, "page": page, "reading_a": value, "reading_b": value}


def not_stated(name):
    return {"fact": name, "status": "not_stated", "value": None, "unit": None,
            "source_text": None, "page": None, "reading_a": None, "reading_b": None}


def cannot_verify(name, reading_a, reading_b, quote=None, page=None):
    return {"fact": name, "status": "cannot_verify", "value": None, "unit": None,
            "source_text": quote, "page": page, "reading_a": reading_a, "reading_b": reading_b}


def reading(language: str, facts: list[Fact]) -> DocumentReading:
    return {
        "language_hint": language, "page_count": 1, "model_a": "invented-a", "model_b": "invented-b",
        "quality": {"needs_retake": False, "page_count": 1, "issues": []},
        "facts": facts, "notes": [],
    }


def main_example():
    """One worker. The basic pay lie is from api/samples.py; the rest covers every kind of row."""
    pair = samples.documents()
    sample_pay = samples.result()["facts"][0]
    promise_lines = [
        pair["promise"]["text"],
        "Food allowance: AED 300 per month.",
        "Total package: USD 626 per month.",
        "Duty: 8 hours a day.",
        "Friday is the weekly day off.",
        "Job: AC Technician.",
        "Contract: 2 years.",
        "Agent fee: company pays everything.",
        "No deductions from salary.",
    ]
    contract_lines = [
        pair["contract"]["text"],
        "بدل السكن والطعام: ١١٠٠ درهم شهريًا.",
        "إجمالي الأجر: ٢٣٠٠ درهم شهريًا.",
        "المهنة: عامل نظافة.",
        "مدة العقد: سنتان.",
        "يتحمل العامل تكاليف الاستقدام.",
        "يحتفظ صاحب العمل بجواز سفر العامل.",
        "لا يجوز الخصم من الأجر.",
    ]
    documents = {
        "promise": {"language": "en", "text": "\n".join(promise_lines)},
        "contract": {"language": "ar", "text": "\n".join(contract_lines)},
    }
    promise = reading("en", [
        sample_pay["promise"],
        read("allowances", 300, "AED/month", promise_lines[1]),
        read("total_pay", 626, "USD/month", promise_lines[2]),
        read("daily_hours", 8, "hours/day", promise_lines[3]),
        read("days_off", 1, "days/week", promise_lines[4]),
        read("job_title", "AC Technician", None, promise_lines[5]),
        read("contract_length_months", 24, "months", promise_lines[6]),
        not_stated("probation_days"),
        cannot_verify("recruitment_fees_paid_by", "employer", "shared", promise_lines[7], 1),
        not_stated("passport_kept_by_employer"),
        read("deductions_permitted", False, None, promise_lines[8]),
    ])
    contract = reading("ar", [
        sample_pay["contract"],
        read("allowances", 1100, "AED/month", contract_lines[1]),
        read("total_pay", 2300, "AED/month", contract_lines[2]),
        cannot_verify("daily_hours", None, None),
        not_stated("days_off"),
        read("job_title", "Cleaner", None, contract_lines[3]),
        cannot_verify("contract_length_months", 24, 12, contract_lines[4], 1),
        not_stated("probation_days"),
        read("recruitment_fees_paid_by", "worker", None, contract_lines[5]),
        read("passport_kept_by_employer", True, None, contract_lines[6]),
        read("deductions_permitted", False, None, contract_lines[7]),
    ])
    return samples.example()["workerName"], check_readings(promise, contract, documents, invented=True)


def earlier_example():
    """A second worker from the same recruiter, with parts the saved record cannot keep."""
    documents = {
        "promise": {"language": "en", "text": ""},
        "contract": {"language": "ar", "text": ""},
    }
    promise = reading("en", [
        read("basic_pay", 2000, "JOD/month", "Salary 2000."),
        read("daily_hours", 48, "hours/week", "48 hours a week."),
        read("job_title", "Driver (Dammam)", None, "Driver (Dammam)."),
        *[not_stated(name) for name in (
            "allowances", "total_pay", "days_off", "contract_length_months", "probation_days",
            "recruitment_fees_paid_by", "passport_kept_by_employer", "deductions_permitted")],
    ])
    contract = reading("ar", [
        read("basic_pay", 1400, "JOD/month", "الأجر الأساسي ١٤٠٠."),
        read("daily_hours", 8, "hours/day", "ثماني ساعات يوميًا."),
        read("job_title", "Driver", None, "السائق."),
        *[not_stated(name) for name in (
            "allowances", "total_pay", "days_off", "contract_length_months", "probation_days",
            "recruitment_fees_paid_by", "passport_kept_by_employer", "deductions_permitted")],
    ])
    return "Suresh Yadav", check_readings(promise, contract, documents, invented=True)


def build() -> dict:
    worker, result = main_example()
    result["id"] = "example"
    earlier_worker, earlier = earlier_example()
    earlier["id"] = "example-earlier"

    with tempfile.TemporaryDirectory() as folder:
        store = SQLiteCaseStore(Path(folder) / "cases.sqlite")
        first = store.save(earlier, earlier_worker, RECRUITER)
        second = store.save(result, worker, RECRUITER)
        saved = {
            "SD-001": (store.get(first["id"]), "2026-11-30", "in_review"),
            "SD-002": (store.get(second["id"]), "2026-12-14", "new"),
        }
    new_ids = {record["id"]: new_id for new_id, (record, _, _) in saved.items()}
    dates = {new_id: date for new_id, (_, date, _) in saved.items()}
    cases = []
    for new_id, (record, date, status) in saved.items():
        record["id"], record["openedOn"], record["status"] = new_id, date, status
        record["result"]["id"] = "example-earlier" if new_id == "SD-001" else "example"
        for match in record["recruiter"]["matches"]:
            match["caseId"] = new_ids[match["caseId"]]
            match["openedOn"] = dates[match["caseId"]]
        cases.append(record)
    cases.sort(key=lambda record: record["id"], reverse=True)

    return {
        "example": {"workerName": worker, "documents": result["documents"]},
        "result": result,
        "cases": cases,
    }


def main() -> int:
    text = json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    if "--check" in sys.argv:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
            print(f"{OUTPUT.relative_to(ROOT)} is out of date. Run: python3 web/scripts/build-demo-data.py")
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
