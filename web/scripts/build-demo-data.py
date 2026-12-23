"""Rebuild the invented data of the web app by running the real comparison engine.

- web/src/lib/api/demo-data.json: "Try the example" and the sample cases. The example is the invented
  Saudi case of testset/demo, the same story as the home page. Its words and readings are taken from
  there, and the build fails if the outcome is not the one in testset/demo/expected.json.
- web/e2e/every-row.json: for tests only, never shown. One pair with every kind of row the engine can
  produce. Its first lines and basic pay come from api/samples.py.

Nothing here is hand-written output: every status, direction, rounding note and warning comes from
engine.compare, engine.warnings and api.cases.

Run from anywhere:  python3 web/scripts/build-demo-data.py
Check it is current: python3 web/scripts/build-demo-data.py --check
"""

import ast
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
EVERY_ROW = ROOT / "web" / "e2e" / "every-row.json"

DEMO = ROOT / "testset" / "demo"
# Of the three variants, the one whose offer everyone can read next to an English or a Hindi screen.
VARIANT = "english_promise"
WORKER = "Arjun Kumar"  # invented, testset/demo/README.md
EXPECTED = json.loads((DEMO / "expected.json").read_text(encoding="utf-8"))
RECRUITER = EXPECTED["contract_expected"]["recruiting_agent_name"]["value"]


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


def demo_lines(name: str) -> list[str]:
    """The lines of a document, from the constants in testset/demo/generate.py.

    Read without importing that file, because it needs the picture and PDF packages and this script does not.
    """
    scope: dict = {}
    for node in ast.parse((DEMO / "generate.py").read_text(encoding="utf-8")).body:
        target = node.target if isinstance(node, ast.AnnAssign) else node.targets[0] if isinstance(node, ast.Assign) else None
        if isinstance(target, ast.Name) and (target.id.startswith("INVENTED_") or target.id == name):
            scope[target.id] = eval(compile(ast.Expression(node.value), "generate.py", "eval"), scope)  # noqa: S307
    return [text for _key, text in scope[name]]


def demo_reading(side: str, language: str) -> DocumentReading:
    """What both invented readers found. They agree on every fact, or this is not the demo case."""
    variant = json.loads((DEMO / "model_readings.json").read_text(encoding="utf-8"))["variants"][VARIANT]
    first, second = variant[f"{side}_reading_a"], variant[f"{side}_reading_b"]
    facts = []
    for name, wanted in EXPECTED[f"{side}_expected"].items():
        for found in (first[name], second[name]):
            if {key: found.get(key) for key in ("status", "value", "unit")} != wanted:
                raise SystemExit(f"testset/demo: {side} {name} is not what expected.json says")
        found = first[name]
        facts.append(
            read(name, found["value"], found["unit"], found["source_text"], found["page"])
            if found["status"] == "read" else not_stated(name))
    return reading(language, facts)


def saudi_example():
    """Basic pay 2,200 to 1,600 SAR, free housing to 600 SAR, no fees to 65,000 INR paid by the worker."""
    offer, clauses = demo_lines("ENGLISH_PROMISE_LINES"), demo_lines("CONTRACT_CLAUSE_LINES")
    documents = {
        "promise": {"language": "en", "text": "\n".join(offer)},
        "contract": {"language": "ar", "text": "\n".join(clauses)},
    }
    result = check_readings(demo_reading("promise", "en"), demo_reading("contract", "ar"), documents, invented=True)

    outcome = {
        row["fact"]: row["status"] if row["status"] != "changed"
        else "changed_undetermined" if row["change_direction"] == "undetermined" else row["change_direction"]
        for row in result["facts"]
    }
    warnings = sorted((warning["fact"], warning["indicator"]) for warning in result["warnings"])
    fee = {key: result["recruiter_facts"]["fee_comparison"].get(key) for key in ("status", "change_direction")}
    rules = {flag["rule_id"]: flag["status"] for flag in result["rule_flags"]}
    if (
        outcome != EXPECTED["compare_expected"]
        or warnings != sorted(EXPECTED["expected_warnings"].items())
        or fee != EXPECTED["recruiter_compare_expected"]["fee_comparison"]
        or not EXPECTED["expected_rule_flags"].items() <= rules.items()
    ):
        raise SystemExit(f"Not what testset/demo/expected.json says: {outcome}, {warnings}, {fee}, {rules}")
    return result


def every_row():
    """For tests. The basic pay lie is from api/samples.py; the rest covers every kind of row."""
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
    return check_readings(promise, contract, documents, invented=True)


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
        cannot_verify("probation_days", 90, 60),
        *[not_stated(name) for name in (
            "allowances", "total_pay", "days_off", "contract_length_months",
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
    result = saudi_example()
    result["id"] = "example"
    earlier_worker, earlier = earlier_example()
    earlier["id"] = "example-earlier"

    with tempfile.TemporaryDirectory() as folder:
        store = SQLiteCaseStore(Path(folder) / "cases.sqlite")
        first = store.save(earlier, earlier_worker, RECRUITER)
        second = store.save(result, WORKER, RECRUITER)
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
        "example": {"workerName": WORKER, "documents": result["documents"]},
        "result": result,
        "cases": cases,
    }


def main() -> int:
    outputs = {OUTPUT: build(), EVERY_ROW: {**every_row(), "id": "every-row"}}
    for path, data in outputs.items():
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if "--check" not in sys.argv:
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}")
        elif not path.exists() or path.read_text(encoding="utf-8") != text:
            print(f"{path.relative_to(ROOT)} is out of date. Run: python3 web/scripts/build-demo-data.py")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
