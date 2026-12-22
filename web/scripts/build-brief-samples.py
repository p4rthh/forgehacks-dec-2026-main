"""Writes the invented cases and their draft briefs that the web app and its tests use.

Real output of case_agent (code only, no model is called) on invented cases.
Run from anywhere: python3 web/scripts/build-brief-samples.py [--check]
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from case_agent import text  # noqa: E402
from case_agent.agent import run_agent  # noqa: E402
from case_agent.samples import inputs  # noqa: E402

DEMO = ROOT / "web/src/lib/api/demo-data.json"
BRIEFS = ROOT / "web/src/lib/brief/sample-briefs.json"
CASES = ROOT / "web/e2e/sample-cases.json"
# The demo cases do not say their country; the brief tool needs one and never prints it.
DEMO_COUNTRY = "AE"
STATUS = {"new": "new", "in_review": "in_progress"}


def demo_inputs() -> dict[str, dict]:
    def case(item: dict) -> dict:
        result = item["result"]
        return {
            "id": item["id"], "openedOn": item["openedOn"], "country": DEMO_COUNTRY,
            "contractLanguage": result["documents"]["contract"]["language"], "invented": item["invented"],
            "status": STATUS[item["status"]], "facts": result["facts"], "warnings": result["warnings"],
            "recruiter": {"name": item["recruiter"]["recruiterName"], "licence": ""},
        }

    cases = [case(item) for item in json.loads(DEMO.read_text())["cases"]]
    return {c["id"]: {"case": c, "matches": [o for o in cases if o is not c]} for c in cases}


def short(brief: dict) -> dict:
    """Only what the screen shows."""
    return {
        "caseId": brief["case_id"],
        "invented": brief["invented"],
        "notice": {"en": brief["notice_en"], "hi": brief["notice_hi"]},
        "sections": [
            {
                "id": name,
                "title": dict(zip(("en", "hi"), text.SECTIONS[name])),
                "lines": {"en": [row["en"] for row in rows], "hi": [row["hi"] for row in rows]},
            }
            for name, rows in brief["sections"].items() if rows
        ],
    }


def main() -> None:
    samples = {str(key): value for key, value in inputs().items()}
    briefs = {key: short(run_agent(value, None)) for key, value in {**demo_inputs(), **samples}.items()}
    outputs = {
        BRIEFS: {key: value for key, value in briefs.items() if key.startswith("SD-")},
        CASES: {
            "cases": [value["case"] for value in samples.values()],
            "briefs": {key: value for key, value in briefs.items() if key in samples},
        },
    }
    for path, data in outputs.items():
        wanted = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
        if "--check" not in sys.argv:
            path.write_text(wanted)
        elif not path.exists() or path.read_text() != wanted:
            sys.exit(f"{path.relative_to(ROOT)} is out of date: run python3 web/scripts/build-brief-samples.py")


main()
