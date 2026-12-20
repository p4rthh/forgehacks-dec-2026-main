"""Offline unit tests for India-to-Gulf corridor rules and neutral rule_flags output."""

from __future__ import annotations

import re
import unittest

from api.checks import check_readings
from api.formats import FACT_NAMES, DocumentReading, Fact, FactName
from engine.compare import compare
from engine.corridor_rules import corridor_rule_flags, load_rules

FORBIDDEN_WORDS = re.compile(r"\b(?:illegal|legal|safe|unsafe)\b", re.IGNORECASE)


def _fact(name: str, status: str = "not_stated", value=None, unit: str | None = None) -> Fact:
    return {
        "fact": name,  # type: ignore[typeddict-item]
        "status": status,  # type: ignore[typeddict-item]
        "value": value,
        "unit": unit,
        "source_text": f"{name} source" if status == "read" else None,
        "page": 1 if status == "read" else None,
        "reading_a": value if status == "read" else None,
        "reading_b": value if status == "read" else None,
    }


def _reading(overrides: dict[str, Fact] | None = None, *, extra_facts: list[Fact] | None = None) -> DocumentReading:
    facts: list[Fact] = []
    for name in FACT_NAMES:
        facts.append((overrides or {}).get(name, _fact(name)))
    if extra_facts:
        facts.extend(extra_facts)
    return {
        "language_hint": "en",
        "page_count": 1,
        "model_a": "test:a",
        "model_b": "test:b",
        "quality": {"needs_retake": False, "page_count": 1, "issues": []},
        "facts": facts,
        "notes": [],
    }


def _by_rule(flags):
    return {flag["rule_id"]: flag for flag in flags}


def _assert_neutral(test: unittest.TestCase, flags) -> None:
    for flag in flags:
        for field in ("summary", "contract_says", "rule_says"):
            test.assertIsNone(
                FORBIDDEN_WORDS.search(flag[field]),
                f"Non-neutral wording in {flag['rule_id']}.{field}: {flag[field]!r}",
            )
        test.assertTrue(flag["source"]["url"].startswith("https://"))
        test.assertTrue(flag["source"]["quote"].strip())
        test.assertTrue(flag["source"]["checked_date"].strip())


class CorridorRulesTests(unittest.TestCase):
    def test_rules_file_metadata_and_neutral_text(self) -> None:
        rules = load_rules()
        rule_ids = {r["id"] for r in rules}
        self.assertEqual(
            rule_ids,
            {
                "IN_RA_FEE_CAP",
                "SA_MRW_2025",
                "SA_RECRUITMENT_FEES",
                "QA_RECRUITMENT_FEES",
                "QA_PASSPORT_RETURN",
                "OM_RECRUITMENT_FEES",
                "OM_PASSPORT_RETENTION",
            },
        )
        for rule in rules:
            self.assertRegex(rule["checked_date"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertTrue(rule["source"]["url"].startswith("https://"))
            self.assertTrue(rule["source"]["quote"].strip())
            self.assertIsNone(FORBIDDEN_WORDS.search(rule["rule_says"]))

    def test_in_ra_fee_cap_pass_fail_not_stated_cannot_verify_and_currency(self) -> None:
        base_promise = _reading()

        # Pass: exactly at 30,000 + 18% GST = 35,400 INR.
        ok_contract = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 35400, "INR")])
        flags = corridor_rule_flags(compare(base_promise, ok_contract), promise=base_promise, contract=ok_contract)
        _assert_neutral(self, flags)
        self.assertEqual(_by_rule(flags)["IN_RA_FEE_CAP"]["status"], "within_published_rule")

        # Fail: overcharged on contract (65,000 INR).
        bad_contract = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 65000, "INR")])
        flags = corridor_rule_flags(compare(base_promise, bad_contract), promise=base_promise, contract=bad_contract)
        _assert_neutral(self, flags)
        flag = _by_rule(flags)["IN_RA_FEE_CAP"]
        self.assertEqual(flag["status"], "differs_from_rule")
        self.assertIn("65,000 INR", flag["contract_says"])

        # Fail: overcharged fee stated in promise even if contract omits it.
        bad_promise = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 50000, "INR")])
        blank_contract = _reading()
        flags = corridor_rule_flags(compare(bad_promise, blank_contract), promise=bad_promise, contract=blank_contract)
        self.assertEqual(_by_rule(flags)["IN_RA_FEE_CAP"]["status"], "differs_from_rule")

        # Not stated: cannot check, never treated as passing.
        flags = corridor_rule_flags(compare(base_promise, blank_contract), promise=base_promise, contract=blank_contract)
        self.assertEqual(_by_rule(flags)["IN_RA_FEE_CAP"]["status"], "cannot_check")

        # Cannot verify: cannot check.
        cv_contract = _reading(extra_facts=[_fact("recruitment_fee_amount", "cannot_verify")])
        flags = corridor_rule_flags(compare(base_promise, cv_contract), promise=base_promise, contract=cv_contract)
        self.assertEqual(_by_rule(flags)["IN_RA_FEE_CAP"]["status"], "cannot_check")

        # Non-INR currency: cannot check (no invented FX conversion).
        usd_contract = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 1200, "USD")])
        flags = corridor_rule_flags(compare(base_promise, usd_contract), promise=base_promise, contract=usd_contract)
        self.assertEqual(_by_rule(flags)["IN_RA_FEE_CAP"]["status"], "cannot_check")

        # #44 free-visa / no-fee promise (value=0, unit=None) is within published rule, NOT "not stated".
        free_promise = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 0, None)])
        flags = corridor_rule_flags(compare(free_promise, blank_contract), promise=free_promise, contract=blank_contract)
        _assert_neutral(self, flags)
        flag = _by_rule(flags)["IN_RA_FEE_CAP"]
        self.assertEqual(flag["status"], "within_published_rule")
        self.assertIn("0 (no fee) (promise)", flag["contract_says"])

        # #44 ranges: above cap -> differs, below cap -> within, spanning cap -> cannot_check.
        for raw, expected in (
            ("50000-60000", "differs_from_rule"),
            ("10000-20000", "within_published_rule"),
            ("30000-50000", "cannot_check"),
        ):
            with self.subTest(range=raw):
                rc = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", raw, "INR")])
                fl = corridor_rule_flags(compare(base_promise, rc), promise=base_promise, contract=rc)
                _assert_neutral(self, fl)
                self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], expected)

        # #44 approx strings: above cap -> differs, below cap -> cannot_check (approximate).
        for raw, expected in (("approx 70000", "differs_from_rule"), ("approx 25000", "cannot_check")):
            with self.subTest(approx=raw):
                ac = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", raw, "INR")])
                fl = corridor_rule_flags(compare(base_promise, ac), promise=base_promise, contract=ac)
                _assert_neutral(self, fl)
                self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], expected)

        # Mixed docs: valid 20,000 INR on one side + USD or unparseable range on the other -> never falsely passes.
        ok_promise = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 20000, "INR")])
        for bad_other in (
            _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 1200, "USD")]),
            _reading(extra_facts=[_fact("recruitment_fee_amount", "read", "30000-50000", "INR")]),
            _reading(extra_facts=[_fact("recruitment_fee_amount", "read", "approx 25000", "INR")]),
            _reading(extra_facts=[_fact("recruitment_fee_amount", "read", "TBD", "INR")]),
        ):
            with self.subTest(other=bad_other["facts"][-1]["value"]):
                fl = corridor_rule_flags(compare(ok_promise, bad_other), promise=ok_promise, contract=bad_other)
                self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], "cannot_check")

        # Mixed docs: 20,000 INR on promise + 50000-60000 INR on contract -> differs_from_rule attributed to contract.
        over_range = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", "50000-60000", "INR")])
        fl = corridor_rule_flags(compare(ok_promise, over_range), promise=ok_promise, contract=over_range)
        self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], "differs_from_rule")
        self.assertIn("(contract)", _by_rule(fl)["IN_RA_FEE_CAP"]["contract_says"])

        # Reversed ranges: normalized bounds before cap check.
        for raw, expected in (
            ("60000-50000", "differs_from_rule"),
            ("50000-30000", "cannot_check"),
            ("20000-10000", "within_published_rule"),
        ):
            with self.subTest(reversed_range=raw):
                rc = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", raw, "INR")])
                fl = corridor_rule_flags(compare(base_promise, rc), promise=base_promise, contract=rc)
                _assert_neutral(self, fl)
                self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], expected)

        # Approx phrasing variants and boundary.
        for raw, expected in (
            ("approx 70000", "differs_from_rule"),
            ("approx 35400", "cannot_check"),
            ("about 25000", "cannot_check"),
            ("~40000", "differs_from_rule"),
        ):
            with self.subTest(approx_variant=raw):
                ac = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", raw, "INR")])
                fl = corridor_rule_flags(compare(base_promise, ac), promise=base_promise, contract=ac)
                _assert_neutral(self, fl)
                self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], expected)

        # Mixed currencies across promise and contract.
        over_inr_promise = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 50000, "INR")])
        usd_doc = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 500, "USD")])
        fl = corridor_rule_flags(compare(over_inr_promise, usd_doc), promise=over_inr_promise, contract=usd_doc)
        self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], "differs_from_rule")
        self.assertIn("(promise)", _by_rule(fl)["IN_RA_FEE_CAP"]["contract_says"])

        ok_inr_contract = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 20000, "INR")])
        fl = corridor_rule_flags(compare(usd_doc, ok_inr_contract), promise=usd_doc, contract=ok_inr_contract)
        self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], "cannot_check")

        approx_usd_contract = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", "approx 500", "USD")])
        fl = corridor_rule_flags(compare(ok_promise, approx_usd_contract), promise=ok_promise, contract=approx_usd_contract)
        self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], "cannot_check")

        # Negative fee string is unparseable -> cannot_check.
        neg_contract = _reading(extra_facts=[_fact("recruitment_fee_amount", "read", "-500", "INR")])
        fl = corridor_rule_flags(compare(base_promise, neg_contract), promise=base_promise, contract=neg_contract)
        self.assertEqual(_by_rule(fl)["IN_RA_FEE_CAP"]["status"], "cannot_check")

    def test_country_inference_prefers_contract_over_promise(self) -> None:
        promise = _reading({"allowances": _fact("allowances", "read", 200, "QAR/month")})
        contract = _reading({"total_pay": _fact("total_pay", "read", 2000, "OMR/month")})
        flags = corridor_rule_flags(compare(promise, contract), promise=promise, contract=contract)
        countries = {f["country"] for f in flags}
        self.assertEqual(countries, {"IN", "OM"})

    def test_sa_mrw_2025_pass_fail_not_stated_cannot_verify_and_alias(self) -> None:
        promise = _reading()

        # Pass: AC Technician at 2,000 SAR/month (alias -> air conditioning technician).
        ok = _reading({
            "job_title": _fact("job_title", "read", "AC Technician"),
            "basic_pay": _fact("basic_pay", "read", 2000, "SAR/month"),
        })
        flags = corridor_rule_flags(compare(promise, ok), promise=promise, contract=ok)
        _assert_neutral(self, flags)
        self.assertEqual(_by_rule(flags)["SA_MRW_2025"]["status"], "within_published_rule")

        # Fail: Electrician below 3,000 SAR/month.
        low = _reading({
            "job_title": _fact("job_title", "read", "Electrician"),
            "basic_pay": _fact("basic_pay", "read", 1800, "SAR/month"),
        })
        flags = corridor_rule_flags(compare(promise, low), promise=promise, contract=low)
        _assert_neutral(self, flags)
        sa_flag = _by_rule(flags)["SA_MRW_2025"]
        self.assertEqual(sa_flag["status"], "differs_from_rule")
        self.assertIn("1,800 SAR/month", sa_flag["contract_says"])
        self.assertIn("3,000 SAR/month", sa_flag["summary"])

        # Not stated: pay omitted -> cannot_check.
        no_pay = _reading({"job_title": _fact("job_title", "read", "Mason")})
        flags = corridor_rule_flags(compare(promise, no_pay), promise=promise, contract=no_pay, country="SA")
        self.assertEqual(_by_rule(flags)["SA_MRW_2025"]["status"], "cannot_check")

        # Cannot verify: disagreement on basic_pay -> cannot_check.
        cv_pay = _reading({
            "job_title": _fact("job_title", "read", "Mason"),
            "basic_pay": _fact("basic_pay", "cannot_verify"),
        })
        flags = corridor_rule_flags(compare(promise, cv_pay), promise=promise, contract=cv_pay, country="SA")
        self.assertEqual(_by_rule(flags)["SA_MRW_2025"]["status"], "cannot_check")

        # Unknown job title -> cannot_check.
        unknown = _reading({
            "job_title": _fact("job_title", "read", "Quantum Welder"),
            "basic_pay": _fact("basic_pay", "read", 5000, "SAR/month"),
        })
        flags = corridor_rule_flags(compare(promise, unknown), promise=promise, contract=unknown)
        self.assertEqual(_by_rule(flags)["SA_MRW_2025"]["status"], "cannot_check")

    def test_employer_pays_fees_for_sa_qa_om(self) -> None:
        promise = _reading()
        for currency, country, rule_id in (
            ("SAR/month", "SA", "SA_RECRUITMENT_FEES"),
            ("QAR/month", "QA", "QA_RECRUITMENT_FEES"),
            ("OMR/month", "OM", "OM_RECRUITMENT_FEES"),
        ):
            with self.subTest(country=country):
                ok = _reading({
                    "basic_pay": _fact("basic_pay", "read", 2000, currency),
                    "recruitment_fees_paid_by": _fact("recruitment_fees_paid_by", "read", "employer"),
                })
                bad = _reading({
                    "basic_pay": _fact("basic_pay", "read", 2000, currency),
                    "recruitment_fees_paid_by": _fact("recruitment_fees_paid_by", "read", "worker"),
                })
                shared = _reading({
                    "basic_pay": _fact("basic_pay", "read", 2000, currency),
                    "recruitment_fees_paid_by": _fact("recruitment_fees_paid_by", "read", "shared"),
                })
                missing = _reading({"basic_pay": _fact("basic_pay", "read", 2000, currency)})
                cv = _reading({
                    "basic_pay": _fact("basic_pay", "read", 2000, currency),
                    "recruitment_fees_paid_by": _fact("recruitment_fees_paid_by", "cannot_verify"),
                })

                for doc, expected in (
                    (ok, "within_published_rule"),
                    (bad, "differs_from_rule"),
                    (shared, "differs_from_rule"),
                    (missing, "cannot_check"),
                    (cv, "cannot_check"),
                ):
                    flags = corridor_rule_flags(compare(promise, doc), promise=promise, contract=doc)
                    _assert_neutral(self, flags)
                    self.assertEqual(_by_rule(flags)[rule_id]["status"], expected)

    def test_passport_rules_for_qa_and_om(self) -> None:
        promise = _reading()
        for currency, country, rule_id in (
            ("QAR/month", "QA", "QA_PASSPORT_RETURN"),
            ("OMR/month", "OM", "OM_PASSPORT_RETENTION"),
        ):
            with self.subTest(country=country):
                ok = _reading({
                    "basic_pay": _fact("basic_pay", "read", 2000, currency),
                    "passport_kept_by_employer": _fact("passport_kept_by_employer", "read", False),
                })
                bad = _reading({
                    "basic_pay": _fact("basic_pay", "read", 2000, currency),
                    "passport_kept_by_employer": _fact("passport_kept_by_employer", "read", True),
                })
                missing = _reading({"basic_pay": _fact("basic_pay", "read", 2000, currency)})
                cv = _reading({
                    "basic_pay": _fact("basic_pay", "read", 2000, currency),
                    "passport_kept_by_employer": _fact("passport_kept_by_employer", "cannot_verify"),
                })

                for doc, expected in (
                    (ok, "within_published_rule"),
                    (bad, "differs_from_rule"),
                    (missing, "cannot_check"),
                    (cv, "cannot_check"),
                ):
                    flags = corridor_rule_flags(compare(promise, doc), promise=promise, contract=doc)
                    _assert_neutral(self, flags)
                    self.assertEqual(_by_rule(flags)[rule_id]["status"], expected)

    def test_check_readings_attaches_optional_rule_flags(self) -> None:
        promise = _reading({"basic_pay": _fact("basic_pay", "read", 2200, "SAR/month")})
        contract = _reading(
            {
                "job_title": _fact("job_title", "read", "Electrician"),
                "basic_pay": _fact("basic_pay", "read", 1500, "SAR/month"),
                "recruitment_fees_paid_by": _fact("recruitment_fees_paid_by", "read", "worker"),
            },
            extra_facts=[_fact("recruitment_fee_amount", "read", 45000, "INR")],
        )
        result = check_readings(
            promise,
            contract,
            {"promise": {"language": "en", "text": ""}, "contract": {"language": "ar", "text": ""}},
            invented=True,
        )
        self.assertIn("rule_flags", result)
        flags = _by_rule(result["rule_flags"])
        self.assertEqual(flags["IN_RA_FEE_CAP"]["status"], "differs_from_rule")
        self.assertEqual(flags["SA_MRW_2025"]["status"], "differs_from_rule")
        self.assertEqual(flags["SA_RECRUITMENT_FEES"]["status"], "differs_from_rule")
        _assert_neutral(self, result["rule_flags"])


if __name__ == "__main__":
    unittest.main()
