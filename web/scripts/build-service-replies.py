"""Rebuild web/src/lib/service-replies.json: real replies of the check service, for the offline tests.

Every reply comes from the service's own code (api.scam_check, api.job_market, api.checks).
"no_signs_found" and "no_signs_in_translation" cannot happen in fixture mode, because they need
the model and Kariaa to answer. For those, stand-ins give the answer, as api/test_scam_check.py
does. Nothing is sent anywhere. All messages and jobs are invented.

Run from anywhere:   python3 web/scripts/build-service-replies.py
Check it is current: python3 web/scripts/build-service-replies.py --check
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from api.checks import check_readings  # noqa: E402
from api.job_market import JobMarket, _fixture_call  # noqa: E402
from api.scam_check import KariaaSignal, UpstreamUnavailable, check_message  # noqa: E402

OUTPUT = ROOT / "web" / "src" / "lib" / "service-replies.json"

CLEAN = "We are hiring drivers in Dubai. Free visa and food provided."
RISKY = (
    "We are hiring drivers in Dubai.\n"
    "Give your original passport to our agent.\n"
    "You must pay a registration fee of Rs 5000 first.\n"
    "Write to invented.recruiter@gmail.com"
)


def refuse(*_args, **_kwargs):
    """Stands in for a service that is down, and for any call that must not be made."""
    raise UpstreamUnavailable


def model(*signs):
    return lambda _prompt: json.dumps({"signs": [{"label": label, "quote": quote} for label, quote in signs]})


def message_check() -> dict:
    def check(text, *, kariaa=(), says=model(), translator=refuse):
        answer = kariaa if callable(kariaa) else lambda _text: list(kariaa)
        return check_message(text, consent=True, translator=translator, kariaa=answer, model=says)

    return {
        "signs_found_without_consent": check_message(RISKY, consent=False),
        "could_not_check_in_fixture_mode": check_message(CLEAN, consent=True, fixture_mode=True),
        "no_signs_found": check(CLEAN),
        "no_signs_in_translation": check("दुबई में ड्राइवर की नौकरी है।", translator=lambda **_: "There is a driver job in Dubai."),
        "signs_found_in_translation": check(
            "दुबई में ड्राइवर की नौकरी है।", translator=lambda **_: "There is a driver job in Dubai.",
            kariaa=[KariaaSignal("urgency_pressure", "low", "There is a driver job in Dubai.")],
        ),
        "signs_found_by_all": check(
            RISKY,
            says=model(("intimidation_and_threats", "You must pay a registration fee"), ("deception", "We are hiring drivers in Dubai")),
            kariaa=[
                KariaaSignal("urgency_pressure", "elevated", "We are hiring drivers in Dubai."),
                KariaaSignal("no_company_named", "low", ""),
                KariaaSignal("a_code_kariaa_adds_later", "low", "We are hiring drivers in Dubai."),
            ],
        ),
        "model_could_not_check": check(CLEAN, says=refuse),
        "kariaa_could_not_check": check(CLEAN, kariaa=refuse),
    }


def job_market() -> dict:
    live = JobMarket(refuse, refuse)
    fixture = JobMarket(_fixture_call, lambda _text: [], invented=True)

    def lookup(market, **fields):
        body = {"job_title": "Electrician", "country": "AE", "monthly_pay": 2000, "currency": "AED", **fields}
        return market.lookup(json.dumps(body).encode(), "application/json")

    try:
        return {
            "without_consent": lookup(live, consent=False),
            "no_english_job_title": lookup(live, job_title="बिजली मिस्त्री", consent=True),
            "could_not_check": lookup(live, consent=True),
            "found": lookup(fixture, consent=True),
        }
    finally:
        live.close()
        fixture.close()


def contract_check() -> dict:
    """The promise states no total, so the engine works it out. The contract states one."""
    def fact(name, value=None, unit=None, quote=None):
        return {
            "fact": name, "status": "not_stated" if value is None else "read", "value": value, "unit": unit,
            "source_text": quote, "page": None if value is None else 1, "reading_a": value, "reading_b": value,
        }

    def reading(language, facts):
        return {
            "language_hint": language, "page_count": 1, "model_a": "invented-a", "model_b": "invented-b",
            "quality": {"needs_retake": False, "page_count": 1, "issues": []}, "facts": facts, "notes": [],
        }

    pay = [fact("basic_pay", 1200, "AED/month", "Basic 1200"), fact("allowances", 300, "AED/month", "Food 300")]
    blank = {"language": "en", "text": ""}
    result = check_readings(
        reading("en", [*pay, fact("total_pay")]),
        reading("en", [*pay, fact("total_pay", 1500, "AED/month", "Total 1500")]),
        {"promise": blank, "contract": blank}, invented=True,
    )
    result["id"] = "worked-out-total"
    return result


def main() -> int:
    replies = {"message_check": message_check(), "job_market": job_market(), "contract_check": contract_check()}
    text = json.dumps(replies, ensure_ascii=False, indent=2) + "\n"
    if "--check" in sys.argv:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
            print(f"{OUTPUT.relative_to(ROOT)} is out of date. Run: python3 web/scripts/build-service-replies.py")
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
