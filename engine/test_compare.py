"""Comparison regressions and the reading-to-case workflow."""

import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from typing import cast

from api import samples
from api.cases import SQLiteCaseStore
from api.checks import check_readings, create_case
from api.formats import FACT_NAMES, DocumentReading, Fact, FactName, FactValue, ReadStatus
from engine.compare import compare
from reader.schema import RawFactExtraction
from reader.verifier import verify_dual_readings
from receipt.summary import build_receipt


def fact(name: FactName, value: FactValue, unit: str | None = None, *,
         status: ReadStatus = "read", quote: str | None = "Cited clause") -> Fact:
    return {"fact": name, "value": value, "unit": unit, "status": status,
            "source_text": quote, "page": 1, "reading_a": value, "reading_b": value}


def reading(*facts: Fact) -> DocumentReading:
    supplied = {item["fact"] for item in facts}
    absent = [fact(name, None, status="not_stated", quote=None)
              for name in FACT_NAMES if name not in supplied]
    return {"language_hint": "en", "page_count": 1, "model_a": "fixture:a", "model_b": "fixture:b",
            "quality": {"needs_retake": False, "page_count": 1, "issues": []},
            "facts": [*facts, *absent], "notes": []}


class ComparisonTests(unittest.TestCase):
    def test_verified_fact_pairs(self):
        cases = [
            ("basic_pay", "١٬٢٠٠", "AED/month", 1200, "AED/month", "same"),
            ("basic_pay", "1,200", "AED/month", 1201, "AED/month", "changed"),
            ("basic_pay", 3673, "AED/month", 3750, "SAR/month", "same"),
            ("basic_pay", 3673, "AED/month", 3720, "SAR/month", "changed"),
            ("basic_pay", 3673, "AED/month", 1000, "XXX/month", "cannot_verify"),
            ("basic_pay", "1,20", "AED/month", 120, "AED/month", "cannot_verify"),
            ("basic_pay", True, "AED/month", 1, "AED/month", "cannot_verify"),
            ("basic_pay", 1000, None, 1000, "AED/month", "cannot_verify"),
            ("basic_pay", 1000, "AED/month", 12000, "AED/year", "same"),
            ("allowances", "free housing", None, "free accommodation", None, "same"),
            ("allowances", "free housing", None, 250, "SAR/month", "changed"),
            ("allowances", "free housing", None, "housing TBD", None, "cannot_verify"),
            ("total_pay", 2000, "SAR/month", 1200, "SAR/month", "changed"),
            ("daily_hours", 8, "hours/day", 10, "hours/day", "changed"),
            ("daily_hours", 8, "hours/day", 48, "hours/week", "cannot_verify"),
            ("daily_hours", 48, "hours/week", 48, "hours/week", "same"),
            ("daily_hours", 25, "hours/day", 25, "hours/day", "cannot_verify"),
            ("days_off", 6, "working days/week", 1, "day off/week", "same"),
            ("days_off", 2, "days/week", 6, "working days/week", "changed"),
            ("days_off", 1.5, "days/week", 1.5, "days/week", "cannot_verify"),
            ("days_off", 8, "days/week", 8, "days/week", "cannot_verify"),
            ("job_title", "AC technician", None, "Air-conditioning technician", None, "same"),
            ("job_title", "A/C technician", None, "electrician", None, "changed"),
            ("job_title", "", None, "electrician", None, "cannot_verify"),
            ("contract_length_months", 2, "years", 24, "months", "same"),
            ("contract_length_months", 2, "years", 12, "months", "changed"),
            ("probation_days", 2, "weeks", 14, "days", "same"),
            ("probation_days", 1, "month", 30, "days", "cannot_verify"),
            ("recruitment_fees_paid_by", "employee", None, "worker", None, "same"),
            ("recruitment_fees_paid_by", "company", None, "worker", None, "changed"),
            ("recruitment_fees_paid_by", "maybe worker", None, "worker", None, "cannot_verify"),
            ("passport_kept_by_employer", False, None, "worker keeps passport", None, "same"),
            ("passport_kept_by_employer", False, None, True, None, "changed"),
            ("passport_kept_by_employer", False, None,
             "employer is not prohibited from keeping passport", None, "cannot_verify"),
            ("deductions_permitted", "deductions are not prohibited", None, True, None, "same"),
            ("deductions_permitted", "deductions are not permitted", None, True, None, "changed"),
        ]
        for name, left, left_unit, right, right_unit, expected in cases:
            with self.subTest(name=name, left=left, right=right, unit=right_unit):
                key = cast(FactName, name)
                items = compare(reading(fact(key, left, left_unit)), reading(fact(key, right, right_unit)))
                result = next(item for item in items if item["fact"] == key)
                self.assertEqual(result["status"], expected)

    def test_weekly_hours_use_the_same_documents_work_schedule(self):
        promise = reading(fact("daily_hours", 8, "hours/day"))
        contract = reading(fact("daily_hours", 48, "hours/week"), fact("days_off", 1, "days/week"))
        items = {item["fact"]: item for item in compare(promise, contract)}
        self.assertEqual(items["daily_hours"]["status"], "same")
        self.assertEqual(items["days_off"]["status"], "missing")

    def test_split_cash_and_free_housing_preserve_evidence(self):
        combined = reading(fact("total_pay", 1500, "AED/month"))
        split = reading(fact("basic_pay", 1200, "AED/month", quote="basic 1200"),
                        fact("allowances", 300, "AED/month", quote="housing 300"))
        total = next(item for item in compare(combined, split) if item["fact"] == "total_pay")
        self.assertEqual(total["status"], "same")
        self.assertEqual(total["contract"]["source_text"], "basic 1200\nhousing 300")
        self.assertEqual(total["contract"]["value"], 1500)
        self.assertIsInstance(total["contract"]["value"], float)
        self.assertEqual(total["contract"]["unit"], "AED/month")
        self.assertIsNone(total["contract"]["reading_a"])

        free = reading(fact("basic_pay", 1500, "AED/month"),
                       fact("allowances", "free housing"))
        total = next(item for item in compare(combined, free) if item["fact"] == "total_pay")
        self.assertEqual(total["status"], "same")

    def test_swapping_a_benefit_for_cash_is_never_called_better_or_worse(self):
        def pay(basic, allowance=None, unit=None):
            facts = [fact("basic_pay", basic, "QAR/month")]
            if allowance is not None:
                facts.append(fact("allowances", allowance, unit))
            return facts

        def cash(basic, amount):
            return pay(basic, amount, "QAR/month")

        house, food = pay(2000, "free housing"), pay(2000, "free food")
        changed = ("changed", "undetermined")
        cases = [
            # label, promise, contract, allowances row, total_pay row
            ("housing became cash", house, cash(2000, 200), changed, changed),
            # An unchanged cash figure stays "same"; the swap is reported on allowances.
            ("housing became cash, same total", house, cash(1800, 200), changed, ("same", None)),
            ("housing left out, same total", house, [fact("total_pay", 2000, "QAR/month")],
             ("missing", None), ("same", None)),
            ("cash became housing", cash(2000, 200), house, changed, changed),
            ("cash became housing, more cash", cash(1800, 200), pay(2500, "free housing"), changed, changed),
            ("food became cash", food, cash(2000, 200), changed, changed),
            ("cash became transport", cash(2000, 200), pay(2000, "transport provided"), changed, changed),
            ("food became housing", food, house, changed, ("same", None)),
            ("food became housing, more cash", food, pay(2500, "free housing"), changed, changed),
            ("same benefits reworded", pay(2000, "free food and accommodation"),
             pay(2000, "Free housing and meals provided."), ("same", None), ("same", None)),
            ("housing gone from the contract", house, [fact("total_pay", 2200, "QAR/month")],
             ("missing", None), changed),
            ("other currency", house, [fact("basic_pay", 2000, "SAR/month"),
                                       fact("allowances", 300, "SAR/month")], changed, changed),
            ("yearly cash", house, [fact("basic_pay", 24000, "QAR/year"),
                                    fact("allowances", 2400, "QAR/year")], changed, changed),
            # Less cash and nothing new in return is still a proven loss.
            ("housing lost and cash cut", house, cash(1500, 200), changed, ("changed", "worse")),
            # A benefit the promise never mentioned does not hide a cash cut.
            ("contract adds housing, cash cut", [fact("total_pay", 2000, "QAR/month")],
             pay(1500, "free housing"), ("missing", None), ("changed", "worse")),
        ]
        for label, promise, contract, allowances, total in cases:
            with self.subTest(label):
                rows = {row["fact"]: row for row in compare(reading(*promise), reading(*contract))}
                for name, expected in (("allowances", allowances), ("total_pay", total)):
                    found = (rows[name]["status"], rows[name].get("change_direction"))
                    self.assertEqual(found, expected, name)

        store_case = check_readings(
            reading(*food), reading(*cash(2000, 200)), samples.documents(), invented=True,
        )
        with tempfile.TemporaryDirectory() as folder:
            record = create_case(
                store_case, SQLiteCaseStore(Path(folder) / "cases.db"),
                worker_name="Invented Worker", recruiter_name="Invented Agency",
            )
        saved = {row["fact"]: row for row in record["result"]["facts"]}
        self.assertEqual(saved["allowances"]["promise"]["value"], "free food")

    def test_housing_swap_with_equal_cash_never_reads_as_no_differences(self):
        def side(basic, allowance, unit=None):
            return reading(fact("basic_pay", basic, "QAR/month"), fact("allowances", allowance, unit),
                           fact("total_pay", 2000, "QAR/month"))

        promise = side(2000, "free housing")
        for label, contract in (("for food", side(2000, "free food")),
                                ("for cash", side(1800, 200, "QAR/month"))):
            with self.subTest(label):
                result = check_readings(promise, contract, samples.documents(), invented=True)
                rows = {row["fact"]: row for row in result["facts"]}
                self.assertEqual(rows["total_pay"]["status"], "same")
                self.assertEqual(rows["allowances"]["status"], "changed")
                for lang in ("en", "hi"):
                    receipt = build_receipt(result, lang)
                    self.assertIsNone(receipt["clean_note"])
                    self.assertIn("allowances", [line["fact"] for line in receipt["changed"]])

    def test_follow_up_job_aliases_preserve_seniority_and_occupation(self):
        cases = [
            ("Maid", "Housemaid", "same"),
            ("Housekeeper", "Housekeeping", "same"),
            ("AC Tech Helper", "AC Technician Helper", "same"),
            ("A. C. Tech Helper", "Aircon Helper", "same"),
            ("Chauffeur-Driver", "Driver", "same"),
            ("AC Tech Helper", "AC Technician", "changed"),
            ("Maid", "Electrician", "changed"),
        ]
        for left, right, expected in cases:
            with self.subTest(left=left, right=right):
                result = check_readings(
                    reading(fact("job_title", left)), reading(fact("job_title", right)),
                    samples.documents(), invented=True,
                )
                job = next(row for row in result["facts"] if row["fact"] == "job_title")
                self.assertEqual(job["status"], expected)
                self.assertEqual(
                    [row["indicator"] for row in result["warnings"] if row["fact"] == "job_title"],
                    ["deception"] if expected == "changed" else [],
                )

    def test_missing_quotes_and_duplicate_facts(self):
        valid = reading(fact("basic_pay", 1500, "AED/month"))
        unquoted = reading(fact("basic_pay", 1500, "AED/month", quote=None))
        self.assertEqual(compare(valid, unquoted)[0]["status"], "cannot_verify")
        self.assertEqual(compare(valid, {**reading(), "facts": []})[0]["status"], "cannot_verify")
        duplicate = reading(fact("basic_pay", 1500, "AED/month"), fact("basic_pay", 2000, "AED/month"))
        self.assertEqual(compare(valid, duplicate)[0]["status"], "cannot_verify")
        blurred = reading(fact("basic_pay", None, status="cannot_verify"))
        self.assertEqual(compare(reading(), blurred)[0]["status"], "cannot_verify")

    def test_missing_is_disambiguated_by_document_statuses(self):
        stated = reading(fact("basic_pay", 1500, "AED/month"))
        examples = [
            (stated, reading(), "read", "not_stated"),
            (reading(), stated, "not_stated", "read"),
            (reading(), reading(), "not_stated", "not_stated"),
        ]
        for promise, contract, left, right in examples:
            with self.subTest(promise=left, contract=right):
                row = compare(promise, contract)[0]
                self.assertEqual(row["status"], "missing")
                self.assertEqual(row["promise"]["status"], left)
                self.assertEqual(row["contract"]["status"], right)
    def total_row(self, promise: DocumentReading, contract: DocumentReading):
        return next(item for item in compare(promise, contract) if item["fact"] == "total_pay")

    def test_a_total_nobody_stated_is_marked_as_worked_out(self):
        basic = fact("basic_pay", 1500, "AED/month", quote="basic 1500")
        for allowance, expected in (
            (fact("allowances", 0, "AED/month", quote="allowances 0"), 1500),
            (fact("allowances", 0, None, quote="No allowances"), 1500),
            (fact("allowances", 300, "AED/month"), 1800),
            (fact("allowances", "free housing"), 1500),
        ):
            with self.subTest(allowance=allowance["value"]):
                row = self.total_row(reading(basic, allowance), reading(basic, allowance))
                for side in ("promise", "contract"):
                    self.assertEqual((row[side]["status"], row[side]["value"]), ("read", expected))
                    self.assertIs(row[side]["worked_out"], True)
                self.assertEqual(row["status"], "same")

    def test_a_total_that_was_read_is_not_marked_as_worked_out(self):
        stated = reading(fact("total_pay", 1500, "AED/month"))
        row = self.total_row(stated, stated)
        self.assertNotIn("worked_out", row["promise"])
        self.assertNotIn("worked_out", row["contract"])

    def test_basic_pay_alone_is_never_turned_into_a_total(self):
        alone = reading(fact("basic_pay", 1500, "AED/month"))
        row = self.total_row(alone, alone)
        for side in ("promise", "contract"):
            self.assertEqual((row[side]["status"], row[side]["value"]), ("not_stated", None))
            self.assertNotIn("worked_out", row[side])

    def test_with_an_unverified_part_the_total_cannot_be_verified(self):
        basic = fact("basic_pay", 1500, "AED/month")
        stated = reading(fact("total_pay", 1500, "AED/month"))
        unclear = {
            "allowances unverified": reading(basic, fact("allowances", None, status="cannot_verify")),
            "allowances without a quote": reading(basic, fact("allowances", 0, "AED/month", quote=None)),
            "non-zero allowances without a unit": reading(basic, fact("allowances", 300, None)),
            "zero allowances in another currency": reading(basic, fact("allowances", 0, "SAR/month")),
            "allowances in other words": reading(basic, fact("allowances", "as per company policy")),
            "basic pay unverified": reading(fact("basic_pay", None, status="cannot_verify"),
                                            fact("allowances", 0, "AED/month")),
            "basic pay is a range": reading(fact("basic_pay", "1500-1800", "AED/month"),
                                            fact("allowances", 0, "AED/month")),
        }
        for label, document in unclear.items():
            for side, pair in (("promise", (document, stated)), ("contract", (stated, document))):
                with self.subTest(label=label, side=side):
                    row = self.total_row(*pair)
                    self.assertEqual(row[side]["status"], "cannot_verify")
                    self.assertIsNone(row[side]["value"])
                    self.assertEqual(row["status"], "cannot_verify")

    def test_a_document_with_no_pay_line_still_states_no_total(self):
        for document in (reading(), reading(fact("allowances", 300, "AED/month"))):
            row = self.total_row(document, document)
            self.assertEqual(row["promise"]["status"], "not_stated")
            self.assertEqual(row["contract"]["status"], "not_stated")

    def test_the_reader_and_the_engine_together(self):
        """A total the reader refused stays refused, and only a clear allowance line gives a worked-out one."""
        def raw(name, value, unit, quote):
            return RawFactExtraction(fact=name, status="read", value=value, unit=unit, source_text=quote, page=1)

        basic = raw("basic_pay", 1500, "SAR/month", "Basic salary 1500 SAR per month")
        for label, allowance, status, value in (
            ("a printed zero", raw("allowances", 0, "SAR/month", "Allowances: 0 SAR per month"), "read", 1500),
            ("none, in words", raw("allowances", "none", None, "Allowances: none"), "cannot_verify", None),
            ("no allowance line", None, "not_stated", None),
        ):
            with self.subTest(label=label):
                # Every other term is one the model answered "not stated"; a missing entry is no answer.
                found = {name: RawFactExtraction(fact=name, status="not_stated") for name in FACT_NAMES}
                found |= {"basic_pay": basic, **({"allowances": allowance} if allowance else {})}
                contract = reading(*(asdict(item) for item in verify_dual_readings(dict(found), dict(found))))
                total = self.total_row(contract, contract)["contract"]
                self.assertEqual((total["status"], total["value"]), (status, value))

    def test_refused_total_is_never_reconstructed(self):
        explicit = reading(fact("total_pay", 1500, "AED/month"))
        refused = reading(fact("basic_pay", 1200, "AED/month"), fact("allowances", 300, "AED/month"),
                          fact("total_pay", None, status="cannot_verify"))
        total = next(item for item in compare(explicit, refused) if item["fact"] == "total_pay")
        self.assertEqual(total["status"], "cannot_verify")


    def test_weekly_totals_take_precedence_over_daily_averages(self):
        promise = reading(fact("daily_hours", 48, "hours/week"), fact("days_off", 1, "days/week"))
        contract = reading(fact("daily_hours", 56, "hours/week"), fact("days_off", 0, "days/week"))
        result = check_readings(promise, contract, samples.documents(), invented=True)
        hours = next(row for row in result["facts"] if row["fact"] == "daily_hours")
        self.assertEqual((hours["status"], hours["change_direction"]), ("changed", "worse"))
        self.assertEqual(
            {warning["fact"] for warning in result["warnings"]},
            {"daily_hours", "days_off"},
        )

    def test_weekly_totals_do_not_depend_on_shift_averages(self):
        cases = [(48, 2, 56, 0, "changed", "worse"), (72, 1, 72, 0, "same", None)]
        for left, left_off, right, right_off, status, direction in cases:
            with self.subTest(left=left, right=right):
                promise = reading(fact("daily_hours", left, "hours/week"), fact("days_off", left_off))
                contract = reading(fact("daily_hours", right, "hours/week"), fact("days_off", right_off))
                result = check_readings(promise, contract, samples.documents(), invented=True)
                hours = next(row for row in result["facts"] if row["fact"] == "daily_hours")
                self.assertEqual((hours["status"], hours.get("change_direction")), (status, direction))

    def test_unknown_daily_schedule_cannot_claim_a_better_week(self):
        daily = reading(fact("daily_hours", 8, "hours/day"))
        weekly = reading(fact("daily_hours", 54, "hours/week"), fact("days_off", 0))
        for left, right in [(daily, weekly), (weekly, daily)]:
            with self.subTest(left=left["facts"][0]["unit"]):
                result = check_readings(left, right, samples.documents(), invented=True)
                hours = next(row for row in result["facts"] if row["fact"] == "daily_hours")
                self.assertEqual((hours["status"], hours["change_direction"]), ("changed", "undetermined"))
                self.assertNotIn("daily_hours", [warning["fact"] for warning in result["warnings"]])

    def test_contract_week_above_all_possible_promise_schedules_warns(self):
        promise = reading(fact("daily_hours", 8, "hours/day"))
        cases = [
            (72, 0, "changed", "worse"),
            (60, 1, "changed", "worse"),
            (72, None, "changed", "worse"),
            (56, 1, "changed", "undetermined"),
            (72, 6, "cannot_verify", None),
        ]
        for weekly_hours, rest_days, status, direction in cases:
            with self.subTest(weekly_hours=weekly_hours, rest_days=rest_days):
                schedule = [fact("days_off", rest_days)] if rest_days is not None else []
                contract = reading(fact("daily_hours", weekly_hours, "hours/week"), *schedule)
                result = check_readings(promise, contract, samples.documents(), invented=True)
                hours = next(row for row in result["facts"] if row["fact"] == "daily_hours")
                self.assertEqual((hours["status"], hours.get("change_direction")), (status, direction))
                self.assertEqual(
                    [warning["indicator"] for warning in result["warnings"] if warning["fact"] == "daily_hours"],
                    ["deception"] if direction == "worse" else [],
                )

    def test_mixed_schedule_units_compare_weekly_totals_when_known(self):
        daily = reading(fact("daily_hours", 8, "hours/day"), fact("days_off", 1, "days/week"))
        weekly = reading(fact("daily_hours", 56, "hours/week"), fact("days_off", 0, "days/week"))
        equivalent = reading(fact("daily_hours", 48, "hours/week"))
        impossible = reading(fact("daily_hours", 56, "hours/week"), fact("days_off", 6, "days/week"))
        for promise, contract, status, direction in [
            (daily, weekly, "changed", "worse"),
            (weekly, daily, "changed", "better"),
            (daily, equivalent, "same", None),
            (daily, impossible, "cannot_verify", None),
        ]:
            with self.subTest(status=status, direction=direction):
                result = check_readings(promise, contract, samples.documents(), invented=True)
                hours = next(row for row in result["facts"] if row["fact"] == "daily_hours")
                self.assertEqual((hours["status"], hours.get("change_direction")), (status, direction))
                self.assertEqual(
                    [row["indicator"] for row in result["warnings"] if row["fact"] == "daily_hours"],
                    ["deception"] if direction == "worse" else [],
                )

    def test_shorter_shifts_with_a_longer_week_are_undetermined(self):
        promise = reading(fact("daily_hours", 9, "hours/day"), fact("days_off", 2, "days/week"))
        for amount, unit in [(8, "hours/day"), (48, "hours/week")]:
            with self.subTest(unit=unit):
                contract = reading(fact("daily_hours", amount, unit), fact("days_off", 1, "days/week"))
                result = check_readings(promise, contract, samples.documents(), invented=True)
                hours = next(row for row in result["facts"] if row["fact"] == "daily_hours")
                self.assertEqual((hours["status"], hours["change_direction"]), ("changed", "undetermined"))
                self.assertEqual([row["fact"] for row in result["warnings"]], ["days_off"])

    def test_currency_allowances_are_reported_and_do_not_hide_larger_cuts(self):
        cases = [
            (3750, "SAR/month", 3672.5, "AED/month", 0.5, "same"),
            (45000, "INR/month", 1724, "AED/month", 2, "same"),
            (377, "BHD/month", 1000, "USD/month", None, "same"),
            (308, "KWD/month", 3670.4, "AED/month", 0.5, "same"),
            (3750, "SAR/month", 3600, "AED/month", None, "changed"),
            (45000, "INR/month", 1650, "AED/month", None, "changed"),
            (3750, "SAR/month", 3749, "SAR/month", None, "changed"),
        ]
        for left, unit_a, right, unit_b, allowance, status in cases:
            with self.subTest(unit_a=unit_a, unit_b=unit_b, right=right):
                result = check_readings(
                    reading(fact("basic_pay", left, unit_a)),
                    reading(fact("basic_pay", right, unit_b)),
                    samples.documents(), invented=True,
                )
                row = result["facts"][0]
                self.assertEqual(row["status"], status)
                if allowance is not None:
                    self.assertEqual(row["currency_rounding"]["rate_date"], "2026-09-30")
                    self.assertEqual(row["currency_rounding"]["allowance_percent"], allowance)
                    self.assertLess(row["currency_rounding"]["change_percent"], 0)
                else:
                    self.assertNotIn("currency_rounding", row)
                self.assertEqual(bool(result["warnings"]), status == "changed")

    def test_job_aliases_avoid_false_deception_warnings(self):
        cases = [("AC-Technician", "Air Conditioning Technician"),
                 ("HVAC Technician", "AC Technician"), ("Chauffeur", "Driver"),
                 ("Waitress", "Waiter"), ("AC Tech", "AC Technician"),
                 ("A.C. Technician", "AC Technician"), ("Air Conditioner Technician", "AC Technician"),
                 ("A. C. Technician", "Aircon"), ("Aircon Technician", "AC Tech"),
                 ("Housemaid", "Domestic Worker"),
                 ("Security Guard", "Security Officer"), ("Cleaner", "Cleaning Worker"),
                 ("AC Technician", "Electrician")]
        for left, right in cases:
            with self.subTest(left=left, right=right):
                result = check_readings(reading(fact("job_title", left)),
                                        reading(fact("job_title", right)),
                                        samples.documents(), invented=True)
                expected = "changed" if right == "Electrician" else "same"
                row = next(item for item in result["facts"] if item["fact"] == "job_title")
                self.assertEqual(row["status"], expected)
                self.assertEqual(bool(result["warnings"]), expected == "changed")


class CaseWorkflowTests(unittest.TestCase):
    def test_compare_warnings_and_private_repeat_case(self):
        promise = reading(fact("basic_pay", 2000, "AED/month"),
                          fact("passport_kept_by_employer", False), fact("deductions_permitted", False))
        contract = reading(fact("basic_pay", 1200, "AED/month"),
                           fact("passport_kept_by_employer", True, quote="Passport will not be returned"),
                           fact("deductions_permitted", True))
        result = check_readings(promise, contract, samples.documents(), invented=True)
        warnings = {item["fact"]: item for item in result["warnings"]}
        self.assertEqual(warnings["basic_pay"]["indicator"], "deception")
        self.assertIn("False promises", warnings["basic_pay"]["source"]["quote"])
        self.assertEqual(warnings["passport_kept_by_employer"]["indicator"],
                         "retention_of_identity_documents")
        self.assertEqual(warnings["deductions_permitted"]["indicator"], "deception")
        self.assertNotIn("recruiter", result)

        with tempfile.TemporaryDirectory() as temp:
            db_path = Path(temp) / "cases.db"
            store = SQLiteCaseStore(db_path)
            result["passport_number"] = "PRIVATE-12345"
            result["documents"]["contract"]["document_path"] = "PRIVATE-12345"
            result["facts"][0]["contract"]["passport_number"] = "PRIVATE-12345"
            first = create_case(result, store, worker_name="Sample Worker", recruiter_name="Demo Recruiter")
            other = create_case(result, store, worker_name="Other Worker", recruiter_name="Other Recruiter")
            second = create_case(result, store, worker_name="Second Worker", recruiter_name="demo   recruiter")
            matches = second["recruiter"]["matches"]
            self.assertEqual([item["caseId"] for item in matches], [first["id"]])
            self.assertNotEqual(matches[0]["caseId"], other["id"])
            self.assertIsNone(first["result"]["facts"][0]["contract"]["source_text"])
            self.assertEqual(first["result"]["facts"][0]["contract"]["value"], 1200)
            self.assertEqual(first["result"]["facts"][0]["contract"]["unit"], "AED/month")
            self.assertEqual(first["result"]["documents"]["contract"]["text"], "")
            self.assertNotIn("PRIVATE-12345", str(first))
            self.assertNotIn(b"PRIVATE-12345", db_path.read_bytes())
            persisted = SQLiteCaseStore(db_path)
            self.assertEqual(len(persisted.summaries()), 3)
            self.assertNotIn("recruiter", persisted.summaries()[0])
            self.assertEqual(second["warningCount"], 3)
            self.assertEqual(second["changedCount"], 3)
            self.assertEqual(persisted.get(second["id"]), second)
            with self.assertRaisesRegex(ValueError, "invented"):
                create_case({**result, "invented": False}, store,
                            worker_name="Sample Worker", recruiter_name="Demo Recruiter")

    def test_adverse_changes_and_improvements_have_opposite_warning_behavior(self):
        cases = [
            (fact("basic_pay", 1500, "AED/month"), fact("basic_pay", 1200, "AED/month"), "deception"),
            (fact("allowances", 600, "AED/month"), fact("allowances", 100, "AED/month"), "deception"),
            (fact("daily_hours", 8, "hours/day"), fact("daily_hours", 12, "hours/day"), "deception"),
            (fact("days_off", 1), fact("days_off", 0), "deception"),
            (fact("probation_days", "3 months"), fact("probation_days", "6 months"), "deception"),
            (fact("probation_days", 3, "months"), fact("probation_days", 6, "months"), "deception"),
            (fact("deductions_permitted", False), fact("deductions_permitted", "conditional"), "deception"),
            (fact("deductions_permitted", "conditional"), fact("deductions_permitted", True), "deception"),
            (fact("contract_length_months", 24), fact("contract_length_months", 36), "deception"),
            (fact("recruitment_fees_paid_by", "employer"),
             fact("recruitment_fees_paid_by", "worker"), "debt_bondage"),
            (fact("passport_kept_by_employer", False),
             fact("passport_kept_by_employer", True, quote="Employer shall keep the worker's passport."),
             "retention_of_identity_documents"),
            (fact("passport_kept_by_employer", False),
             fact("passport_kept_by_employer", True, quote="يحتفظ صاحب العمل بجواز سفر العامل."),
             "retention_of_identity_documents"),
        ]
        for promise, contract, indicator in cases:
            with self.subTest(fact=promise["fact"], term=contract["value"]):
                result = check_readings(reading(promise), reading(contract), samples.documents(), invented=True)
                self.assertEqual([item["indicator"] for item in result["warnings"]], [indicator])
                improved = check_readings(reading(contract), reading(promise), samples.documents(), invented=True)
                row = next(item for item in improved["facts"] if item["fact"] == promise["fact"])
                expected = "undetermined" if promise["fact"] == "contract_length_months" else "better"
                self.assertEqual((row["status"], row["change_direction"]), ("changed", expected))
                self.assertEqual(improved["warnings"], [])

    def test_contract_only_harm_and_missing_promise_evidence(self):
        for contract, expected in [
            (fact("passport_kept_by_employer", True), "retention_of_identity_documents"),
            (fact("recruitment_fees_paid_by", "worker"), "debt_bondage"),
            (fact("recruitment_fees_paid_by", "shared"), "debt_bondage"),
        ]:
            with self.subTest(fact=contract["fact"], value=contract["value"]):
                result = check_readings(reading(), reading(contract), samples.documents(), invented=True)
                row = next(item for item in result["facts"] if item["fact"] == contract["fact"])
                self.assertEqual(row["status"], "missing")
                self.assertEqual([item["indicator"] for item in result["warnings"]], [expected])

        unverified = reading(fact("passport_kept_by_employer", True, quote=None))
        result = check_readings(reading(), unverified, samples.documents(), invented=True)
        self.assertEqual(result["warnings"], [])

    def test_verified_contract_risks_survive_an_unreadable_promise(self):
        cases = [
            (fact("passport_kept_by_employer", True), "retention_of_identity_documents"),
            (fact("recruitment_fees_paid_by", "worker"), "debt_bondage"),
        ]
        for stated, indicator in cases:
            with self.subTest(fact=stated["fact"]):
                unreadable = fact(stated["fact"], None, status="cannot_verify", quote=None)
                result = check_readings(reading(unreadable), reading(stated),
                                        samples.documents(), invented=True)
                row = next(item for item in result["facts"] if item["fact"] == stated["fact"])
                self.assertEqual(row["status"], "cannot_verify")
                self.assertEqual([item["indicator"] for item in result["warnings"]], [indicator])

                unchanged = check_readings(reading(stated), reading(stated),
                                           samples.documents(), invented=True)
                self.assertEqual(unchanged["warnings"], [])

    def test_sample_pay_cut_matches_engine_warning(self):
        result = samples.result()
        self.assertEqual(result["warnings"][0]["indicator"], "deception")
        self.assertEqual(samples.case_summary()["warningCount"], len(result["warnings"]))

    def test_case_retains_structured_job_fee_and_deduction_values(self):
        contract = reading(
            fact("job_title", "AC Tech", quote="Invented wrapper to strip."),
            fact("recruitment_fees_paid_by", "employee"),
            fact("deductions_permitted", "conditional"),
            fact("allowances", "free accommodation"),
            fact("basic_pay", 1200, "ZZZ/month"),
        )
        result = check_readings(reading(), contract, samples.documents(), invented=True)
        warning = next(row for row in result["warnings"] if row["indicator"] == "debt_bondage")
        self.assertEqual(warning["source"]["quote"], "No recruitment fees or related costs")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cases.db"
            store = SQLiteCaseStore(path)
            saved = create_case(result, store, worker_name="Sample Worker", recruiter_name="Sample Recruiter")
            facts = {row["fact"]: row["contract"] for row in saved["result"]["facts"]}
            self.assertEqual(facts["job_title"]["value"], "air conditioning technician")
            self.assertEqual(facts["recruitment_fees_paid_by"]["value"], "worker")
            self.assertEqual(facts["deductions_permitted"]["value"], "conditional")
            self.assertEqual(facts["allowances"]["value"], "free housing")
            self.assertIsNone(facts["basic_pay"]["unit"])
            self.assertNotIn(b"Invented wrapper to strip", path.read_bytes())

    def test_retention_warns_without_explicit_refusal(self):
        promise = reading(fact("passport_kept_by_employer", False))
        contract = reading(fact("passport_kept_by_employer", True, quote="Held for processing"))
        result = check_readings(promise, contract, samples.documents(), invented=True)
        self.assertEqual(len(result["warnings"]), 1)
        self.assertEqual(result["warnings"][0]["indicator"], "retention_of_identity_documents")


if __name__ == "__main__":
    unittest.main()
