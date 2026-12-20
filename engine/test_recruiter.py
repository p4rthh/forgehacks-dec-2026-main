"""Offline unit tests for optional recruiter_facts and fee comparison (#46)."""

from __future__ import annotations

from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from api.checks import check_readings
from api.formats import FACT_NAMES, DocumentReading, Fact, RecruiterFact, RecruiterFactName
from api.reading_service import _live_contract, _live_promise
from engine.recruiter import compare_fee_facts, compare_recruiter_facts


def _fact(name: str, status: str = "not_stated", value=None, unit: str | None = None) -> Fact:
    return {
        "fact": name,  # type: ignore[typeddict-item]
        "status": status,  # type: ignore[typeddict-item]
        "value": value,
        "unit": unit,
        "source_text": f"{name}: {value}" if status == "read" else None,
        "page": 1 if status == "read" else None,
        "reading_a": value if status == "read" else None,
        "reading_b": value if status == "read" else None,
    }


def _recruiter_fact(
    name: RecruiterFactName,
    status: str = "not_stated",
    value=None,
    unit: str | None = None,
    source_text: str | None = ...,  # type: ignore[assignment]
) -> RecruiterFact:
    resolved_source = (f"{name}: {value}" if status == "read" else None) if source_text is ... else source_text
    return {
        "fact": name,
        "status": status,  # type: ignore[typeddict-item]
        "value": value,
        "unit": unit,
        "source_text": resolved_source,
        "page": 1 if status == "read" else None,
        "reading_a": value if status == "read" else None,
        "reading_b": value if status == "read" else None,
    }


def _reading(extra_facts: list[Fact] | None = None, overrides: dict[str, Fact] | None = None) -> DocumentReading:
    facts = [(overrides or {}).get(name, _fact(name)) for name in FACT_NAMES]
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


class RecruiterFactsTests(unittest.TestCase):
    def test_omits_recruiter_facts_when_absent_from_both_readings(self) -> None:
        promise = _reading()
        contract = _reading()
        self.assertIsNone(compare_recruiter_facts(promise, contract))
        result = check_readings(
            promise,
            contract,
            {"promise": {"language": "en", "text": ""}, "contract": {"language": "ar", "text": ""}},
            invented=True,
        )
        self.assertNotIn("recruiter_facts", result)
        self.assertEqual(len(result["facts"]), 11)

    def test_fee_same_changed_free_vs_charged_missing_and_cannot_verify(self) -> None:
        # Same exact INR.
        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 30000, "INR"),
            _fact("recruitment_fee_amount", "read", 30000, "INR"),
        )
        self.assertEqual(row["status"], "same")
        self.assertNotIn("change_direction", row)

        # Both explicit no fee (0, unit=None).
        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 0, None),
            _fact("recruitment_fee_amount", "read", 0, "INR"),
        )
        self.assertEqual(row["status"], "same")

        # Promised free (0, unit=None), contract charges a fee -> changed, worse.
        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 0, None),
            _fact("recruitment_fee_amount", "read", 65000, "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "worse"))

        # Promised fee, contract charges zero -> changed, better.
        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 25000, "INR"),
            _fact("recruitment_fee_amount", "read", 0, None),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "better"))

        # Higher contract fee -> changed, worse; lower -> changed, better.
        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 20000, "INR"),
            _fact("recruitment_fee_amount", "read", 45000, "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "worse"))

        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 30000, "INR"),
            _fact("recruitment_fee_amount", "read", 15000, "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "better"))

        # Missing cases.
        for p, c in (
            (_fact("recruitment_fee_amount"), _fact("recruitment_fee_amount")),
            (_fact("recruitment_fee_amount", "read", 0, None), _fact("recruitment_fee_amount")),
            (_fact("recruitment_fee_amount"), _fact("recruitment_fee_amount", "read", 50000, "INR")),
        ):
            with self.subTest(p=p["status"], c=c["status"]):
                row = compare_fee_facts(p, c)
                self.assertEqual(row["status"], "missing")
                self.assertNotIn("change_direction", row)

        # Cannot verify when either side is cannot_verify.
        for p, c in (
            (_recruiter_fact("recruitment_fee_amount", "cannot_verify"), _recruiter_fact("recruitment_fee_amount", "read", 30000, "INR")),
            (_recruiter_fact("recruitment_fee_amount", "read", 0, None), _recruiter_fact("recruitment_fee_amount", "cannot_verify")),
        ):
            row = compare_fee_facts(p, c)
            self.assertEqual(row["status"], "cannot_verify")

    def test_uncited_read_fee_returns_cannot_verify_not_missing(self) -> None:
        for bad_source in ("", "   ", None):
            with self.subTest(side="promise", source_text=bad_source):
                row = compare_fee_facts(
                    _recruiter_fact("recruitment_fee_amount", "read", 20000, "INR", source_text=bad_source),
                    _recruiter_fact("recruitment_fee_amount", "read", 45000, "INR"),
                )
                self.assertEqual(row["status"], "cannot_verify")
                self.assertEqual(row["promise"]["status"], "cannot_verify")
                self.assertIsNone(row["promise"]["value"])
                self.assertNotIn("change_direction", row)

            with self.subTest(side="contract", source_text=bad_source):
                row = compare_fee_facts(
                    _recruiter_fact("recruitment_fee_amount", "not_stated"),
                    _recruiter_fact("recruitment_fee_amount", "read", 65000, "INR", source_text=bad_source),
                )
                self.assertEqual(row["status"], "cannot_verify")
                self.assertEqual(row["contract"]["status"], "cannot_verify")
                self.assertIsNone(row["contract"]["value"])
                self.assertNotIn("change_direction", row)

    def test_fee_approx_reversed_ranges_spanning_cap_and_mixed_currencies(self) -> None:
        # Approx vs exact / approx vs approx.
        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", 20000, "INR"),
            _recruiter_fact("recruitment_fee_amount", "read", "approx 50000", "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "worse"))

        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", "approx 60000", "INR"),
            _recruiter_fact("recruitment_fee_amount", "read", "approx 20000", "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "better"))

        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", "approx 30000", "INR"),
            _recruiter_fact("recruitment_fee_amount", "read", 30000, "INR"),
        )
        self.assertEqual(row["status"], "cannot_verify")

        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", "about 30000", None),
            _recruiter_fact("recruitment_fee_amount", "read", 30000, "INR"),
        )
        self.assertEqual(row["status"], "cannot_verify")

        # Reversed ranges ("60000-50000").
        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", 20000, "INR"),
            _recruiter_fact("recruitment_fee_amount", "read", "60000-50000", "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "worse"))

        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", "60000-50000", "INR"),
            _recruiter_fact("recruitment_fee_amount", "read", 20000, "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "better"))

        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", "60000-50000", "INR"),
            _recruiter_fact("recruitment_fee_amount", "read", "55000-45000", "INR"),
        )
        self.assertEqual(row["status"], "cannot_verify")

        # Ranges spanning the INR 35,400 published cap.
        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", 0, None),
            _recruiter_fact("recruitment_fee_amount", "read", "30000-50000", "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "worse"))

        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", 35400, "INR"),
            _recruiter_fact("recruitment_fee_amount", "read", "30000-50000", "INR"),
        )
        self.assertEqual(row["status"], "cannot_verify")

        # Mixed currencies with ranges and approx.
        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", "100-150", "USD"),
            _recruiter_fact("recruitment_fee_amount", "read", "20000-30000", "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "worse"))

        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", "500-700", "SAR"),
            _recruiter_fact("recruitment_fee_amount", "read", "500-700", "QAR"),
        )
        self.assertEqual(row["status"], "cannot_verify")

        row = compare_fee_facts(
            _recruiter_fact("recruitment_fee_amount", "read", 20000, "INR"),
            _recruiter_fact("recruitment_fee_amount", "read", "approx 1000", "USD"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "worse"))

    def test_fee_different_currencies_and_ranges(self) -> None:
        # Cross-currency comparison using FX_RATES (INR vs USD): higher USD fee -> worse.
        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 20000, "INR"),
            _fact("recruitment_fee_amount", "read", 1000, "USD"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "worse"))

        # Cross-currency within 2% INR rounding allowance (FX_RATES["INR"]=95.83) -> same with currency_rounding.
        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 9500, "INR"),
            _fact("recruitment_fee_amount", "read", 100, "USD"),
        )
        self.assertEqual(row["status"], "same")
        self.assertIn("currency_rounding", row)

        # Unknown currency -> cannot_verify (no invented rate).
        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 30000, "INR"),
            _fact("recruitment_fee_amount", "read", 500, "XYZ"),
        )
        self.assertEqual(row["status"], "cannot_verify")

        # Disjoint range vs overlapping range.
        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", 20000, "INR"),
            _fact("recruitment_fee_amount", "read", "50000-60000", "INR"),
        )
        self.assertEqual((row["status"], row["change_direction"]), ("changed", "worse"))

        row = compare_fee_facts(
            _fact("recruitment_fee_amount", "read", "20000-40000", "INR"),
            _fact("recruitment_fee_amount", "read", "35000-50000", "INR"),
        )
        self.assertEqual(row["status"], "cannot_verify")

    def test_check_readings_returns_recruiter_facts_and_feeds_in_ra_fee_cap(self) -> None:
        promise = _reading(extra_facts=[
            _fact("recruiting_agent_name", "read", "Example Overseas Agency"),
            _fact("recruiting_agent_license", "read", "B-1234/MUM/PER/1000+/5/9999/2020"),
            _fact("recruitment_fee_amount", "read", 0, None),
        ])
        contract = _reading(extra_facts=[
            _fact("recruiting_agent_name", "read", "Example Overseas Agency"),
            _fact("recruiting_agent_license", "read", "B-1234/MUM/PER/1000+/5/9999/2020"),
            _fact("recruitment_fee_amount", "read", 65000, "INR"),
        ])
        result = check_readings(
            promise,
            contract,
            {"promise": {"language": "en", "text": ""}, "contract": {"language": "ar", "text": ""}},
            invented=True,
        )
        # 11 core facts stay untouched.
        self.assertEqual(len(result["facts"]), 11)
        self.assertEqual({f["fact"] for f in result["facts"]}, set(FACT_NAMES))

        rf = result["recruiter_facts"]
        self.assertEqual(rf["recruiting_agent_name"]["contract"]["value"], "Example Overseas Agency")
        self.assertEqual(rf["recruiting_agent_license"]["contract"]["value"], "B-1234/MUM/PER/1000+/5/9999/2020")
        self.assertEqual(rf["fee_comparison"]["status"], "changed")
        self.assertEqual(rf["fee_comparison"]["change_direction"], "worse")

        # Feeds contract fee directly into #41 IN_RA_FEE_CAP.
        cap_flag = next(f for f in result["rule_flags"] if f["rule_id"] == "IN_RA_FEE_CAP")
        self.assertEqual(cap_flag["status"], "differs_from_rule")
        self.assertIn("65,000 INR (contract)", cap_flag["contract_says"])

    def test_live_readers_enable_include_recruiter_facts(self) -> None:
        mock_reading = MagicMock()
        mock_reading.to_dict.return_value = _reading()
        with patch("api.reading_service._live_adapters", return_value=(object(), object())):
            with patch("reader.promise.read_promise", return_value=mock_reading) as mock_rp:
                _live_promise(text="Free visa, no fee")
            self.assertTrue(mock_rp.call_args.kwargs["include_recruiter_facts"])

            with patch("reader.pipeline.DocumentReaderPipeline") as mock_pipe:
                mock_pipe.return_value.read.return_value = mock_reading
                _live_contract(Path("contract.pdf"))
            self.assertTrue(mock_pipe.call_args.kwargs["include_recruiter_facts"])


if __name__ == "__main__":
    unittest.main()
