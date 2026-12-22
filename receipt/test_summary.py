"""Offline unit tests for receipt/ Hindi & English worker summaries (#7)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

from api.checks import check_readings
from api.formats import FACT_NAMES, CheckResult, DocumentReading, Fact
from receipt import build_receipt
from receipt.summary import _STRINGS

REPO = Path(__file__).resolve().parents[1]
VERDICT_WORDS = re.compile(r"\b(?:scam|fraud|illegal|legal|safe|unsafe)\b", re.IGNORECASE)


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


def _reading(overrides: dict[str, Fact] | None = None, *, extra_facts: list[Fact] | None = None) -> DocumentReading:
    facts = [(overrides or {}).get(name, _fact(name)) for name in FACT_NAMES]
    if extra_facts:
        facts.extend(extra_facts)
    return {
        "language_hint": "en",
        "page_count": 1,
        "model_a": "fixture:a",
        "model_b": "fixture:b",
        "quality": {"needs_retake": False, "page_count": 1, "issues": []},
        "facts": facts,
        "notes": [],
    }


def _result(promise: DocumentReading, contract: DocumentReading) -> CheckResult:
    return check_readings(
        promise,
        contract,
        {"promise": {"language": "en", "text": ""}, "contract": {"language": "ar", "text": ""}},
        invented=True,
    )


def _assert_no_verdict_words(test: unittest.TestCase, receipt: dict) -> None:
    # Check fact/warning/rule/next-step text; disclaimers intentionally state "not legal advice" / "not ... safe".
    for key in ("changed", "missing_from_contract", "not_mentioned", "contract_only", "could_not_verify"):
        for item in receipt[key]:
            test.assertIsNone(VERDICT_WORDS.search(item["text"]), f"Verdict word in {key}: {item['text']!r}")
    for w in receipt["warning_signs"]:
        test.assertIsNone(VERDICT_WORDS.search(w["text"]), f"Verdict word in warning: {w['text']!r}")
    for r in receipt["rule_differences"]:
        test.assertIsNone(VERDICT_WORDS.search(r["text"]), f"Verdict word in rule: {r['text']!r}")


class ReceiptSummaryTests(unittest.TestCase):
    def test_all_four_states_seriousness_order_and_bilingual_parity(self) -> None:
        promise = _reading(
            {
                "basic_pay": _fact("basic_pay", "read", 2200, "SAR/month"),
                "daily_hours": _fact("daily_hours", "read", 8, "hours/day"),
                "days_off": _fact("days_off", "read", 1, "days/week"),
                "job_title": _fact("job_title", "read", "Electrician"),
                "passport_kept_by_employer": _fact("passport_kept_by_employer", "read", False),
                "recruitment_fees_paid_by": _fact("recruitment_fees_paid_by", "read", "employer"),
                "probation_days": _fact("probation_days", "cannot_verify"),
            },
            extra_facts=[
                _fact("recruiting_agent_name", "read", "SECRET AGENT NAME"),
                _fact("recruiting_agent_license", "read", "SECRET-LICENSE-999"),
            ],
        )
        contract = _reading(
            {
                "basic_pay": _fact("basic_pay", "read", 1600, "SAR/month"),
                "daily_hours": _fact("daily_hours", "read", 10, "hours/day"),
                "days_off": _fact("days_off", "not_stated"),  # omitted from contract
                "job_title": _fact("job_title", "read", "Electrician"),  # same
                "passport_kept_by_employer": _fact("passport_kept_by_employer", "read", True),
                "recruitment_fees_paid_by": _fact("recruitment_fees_paid_by", "read", "worker"),
                "deductions_permitted": _fact("deductions_permitted", "read", "as_labour_law_allows"),  # contract-only
                "probation_days": _fact("probation_days", "cannot_verify"),
            },
            extra_facts=[
                _fact("recruiting_agent_name", "read", "SECRET AGENT NAME"),
                _fact("recruiting_agent_license", "read", "SECRET-LICENSE-999"),
            ],
        )
        res = _result(promise, contract)
        en = build_receipt(res, "en")
        hi = build_receipt(res, "hi")

        # Seriousness order: passport, fees, pay, hours.
        expected_changed = [
            "passport_kept_by_employer",
            "recruitment_fees_paid_by",
            "basic_pay",
            "daily_hours",
        ]
        self.assertEqual([r["fact"] for r in en["changed"]], expected_changed)
        self.assertEqual([r["fact"] for r in hi["changed"]], expected_changed)

        # Four buckets strictly separated (+ contract_only separate).
        self.assertEqual([r["fact"] for r in en["missing_from_contract"]], ["days_off"])
        self.assertEqual([r["fact"] for r in en["contract_only"]], ["deductions_permitted"])
        self.assertEqual([r["fact"] for r in en["could_not_verify"]], ["probation_days"])
        self.assertEqual(
            {r["fact"] for r in en["not_mentioned"]},
            {"allowances", "total_pay", "contract_length_months", "recruitment_fee_amount"},
        )

        # Bilingual parity on all fact lists, warnings, rules, and contacts.
        for key in ("missing_from_contract", "contract_only", "could_not_verify", "not_mentioned"):
            self.assertEqual([r["fact"] for r in en[key]], [r["fact"] for r in hi[key]])
        self.assertEqual(
            [(w["fact"], w["indicator"], w["source_url"]) for w in en["warning_signs"]],
            [(w["fact"], w["indicator"], w["source_url"]) for w in hi["warning_signs"]],
        )
        self.assertEqual(
            [(r["rule_id"], r["source_url"]) for r in en["rule_differences"]],
            [(r["rule_id"], r["source_url"]) for r in hi["rule_differences"]],
        )

        # Disclaimers always present; no recruiter/worker names anywhere.
        for receipt in (en, hi):
            self.assertEqual(len(receipt["disclaimers"]), 2)
            self.assertIsNotNone(receipt["invented_notice"])
            self.assertIsNone(receipt["clean_note"])
            self.assertNotIn("SECRET AGENT NAME", json.dumps(receipt, ensure_ascii=False))
            self.assertNotIn("SECRET-LICENSE-999", json.dumps(receipt, ensure_ascii=False))
            self.assertIn("1800 11 3090", receipt["whatsapp_text"])
            self.assertIn("https://emigrate.gov.in/", receipt["whatsapp_text"])
            self.assertIn("https://www.madad.gov.in/madad/", receipt["whatsapp_text"])
            self.assertLess(len(receipt["whatsapp_text"]), 4000)
            _assert_no_verdict_words(self, receipt)

        self.assertIn("legal advice", " ".join(en["disclaimers"]).lower())
        self.assertIn("safe", " ".join(en["disclaimers"]).lower())
        self.assertIn("कानूनी सलाह नहीं", " ".join(hi["disclaimers"]))
        self.assertIn("सुरक्षित है", " ".join(hi["disclaimers"]))

    def test_clean_result_and_everything_unverified(self) -> None:
        same_doc = _reading({
            "basic_pay": _fact("basic_pay", "read", 2500, "SAR/month"),
            "daily_hours": _fact("daily_hours", "read", 8, "hours/day"),
            "days_off": _fact("days_off", "read", 1, "days/week"),
        })
        clean = build_receipt(_result(same_doc, same_doc), "en")
        self.assertEqual(clean["changed"], [])
        self.assertEqual(clean["missing_from_contract"], [])
        self.assertEqual(clean["could_not_verify"], [])
        self.assertEqual(clean["warning_signs"], [])
        self.assertEqual(clean["rule_differences"], [])
        self.assertIsNotNone(clean["clean_note"])
        self.assertIn("does not mean the contract is safe", clean["clean_note"] or "")

        all_cv = _reading({name: _fact(name, "cannot_verify") for name in FACT_NAMES})
        unverified = build_receipt(_result(all_cv, all_cv), "hi")
        self.assertEqual(len(unverified["could_not_verify"]), 11)
        self.assertIsNone(unverified["clean_note"])
        self.assertEqual(unverified["changed"], [])

    def test_weekly_vs_daily_hours_free_housing_and_mixed_currencies(self) -> None:
        promise = _reading({
            "daily_hours": _fact("daily_hours", "read", 8, "hours/day"),
            "days_off": _fact("days_off", "read", 1, "days/week"),
            "allowances": _fact("allowances", "read", "free housing"),
            "basic_pay": _fact("basic_pay", "read", 25000, "INR/month"),
        })
        contract = _reading({
            "daily_hours": _fact("daily_hours", "read", 56, "hours/week"),
            "days_off": _fact("days_off", "read", 1, "days/week"),
            "allowances": _fact("allowances", "read", 300, "SAR/month"),
            "basic_pay": _fact("basic_pay", "read", 1500, "AED/month"),
        })
        en = build_receipt(_result(promise, contract), "en")
        hi = build_receipt(_result(promise, contract), "hi")

        by_en = {row["fact"]: row for row in en["changed"]}
        by_hi = {row["fact"]: row for row in hi["changed"]}
        self.assertIn("8 hours/day", by_en["daily_hours"]["promised"])
        self.assertIn("56 hours/week", by_en["daily_hours"]["contract"])
        self.assertIn("Free housing", by_en["allowances"]["promised"])
        self.assertIn("300 SAR/month", by_en["allowances"]["contract"])
        self.assertIn("25,000 INR/month", by_en["basic_pay"]["promised"])
        self.assertIn("1,500 AED/month", by_en["basic_pay"]["contract"])

        self.assertIn("रोज़ 8 घंटे", by_hi["daily_hours"]["promised"])
        self.assertIn("हफ़्ते में 56 घंटे", by_hi["daily_hours"]["contract"])
        self.assertIn("मुफ़्त रहने की जगह", by_hi["allowances"]["promised"])
        self.assertIn("25,000 INR हर महीने", by_hi["basic_pay"]["promised"])
        self.assertIn("1,500 AED हर महीने", by_hi["basic_pay"]["contract"])

    def test_missing_source_drops_warning_and_rule_lines(self) -> None:
        base = _result(_reading(), _reading())
        base["warnings"] = [
            {"fact": "basic_pay", "indicator": "deception", "source": None},
            {
                "fact": "daily_hours",
                "indicator": "excessive_overtime",
                "source": {"title": "", "url": "https://example.com", "quote": "q"},
            },
            {
                "fact": "passport_kept_by_employer",
                "indicator": "retention_of_identity_documents",
                "source": {"title": "ILO 2025", "url": "", "quote": "q"},
            },
            {
                "fact": "recruitment_fees_paid_by",
                "indicator": "debt_bondage",
                "source": {
                    "title": "ILO indicators 2025, section 3.9",
                    "url": "https://www.ilo.org/example#page=12",
                    "quote": "No recruitment fees or related costs",
                },
            },
        ]
        base["rule_flags"] = [
            {
                "rule_id": "NO_URL",
                "country": "SA",
                "fact": "basic_pay",
                "status": "differs_from_rule",
                "contract_says": "1000 SAR",
                "rule_says": "2000 SAR",
                "summary": "differs",
                "source": {"title": "Missing URL", "url": "", "quote": "q", "checked_date": "2026-12-19"},
            },
            {
                "rule_id": "WITHIN_RULE",
                "country": "SA",
                "fact": "basic_pay",
                "status": "within_published_rule",
                "contract_says": "3000 SAR",
                "rule_says": "2000 SAR",
                "summary": "within",
                "source": {
                    "title": "Official table",
                    "url": "https://example.org/table",
                    "quote": "q",
                    "checked_date": "2026-12-19",
                },
            },
        ]
        receipt = build_receipt(base, "en")
        self.assertEqual([w["fact"] for w in receipt["warning_signs"]], ["recruitment_fees_paid_by"])
        self.assertEqual(receipt["rule_differences"], [])

    def test_existing_invented_demo_data_and_case_001_render_cleanly(self) -> None:
        demo_path = REPO / "web" / "src" / "lib" / "api" / "demo-data.json"
        demo = json.loads(demo_path.read_text(encoding="utf-8"))
        for lang in ("en", "hi"):
            receipt = build_receipt(demo["result"], lang)  # type: ignore[arg-type]
            self.assertEqual(receipt["language"], lang)
            self.assertTrue(receipt["invented_notice"])
            self.assertGreater(len(receipt["contacts"]), 0)
            self.assertTrue(receipt["whatsapp_text"].strip())
            _assert_no_verdict_words(self, receipt)

        with self.assertRaises(ValueError):
            build_receipt(demo["result"], "fr")  # type: ignore[arg-type]

        gt = json.loads((REPO / "testset/cases/case_001/ground_truth.json").read_text(encoding="utf-8"))
        p_ov = {
            name: _fact(name, gt["promise"][name]["status"], gt["promise"][name]["value"], gt["promise"][name]["unit"])
            for name in FACT_NAMES
        }
        c_ov = {
            name: _fact(name, gt["contract"][name]["status"], gt["contract"][name]["value"], gt["contract"][name]["unit"])
            for name in FACT_NAMES
        }
        res_001 = _result(_reading(p_ov), _reading(c_ov))
        en_001 = build_receipt(res_001, "en")
        hi_001 = build_receipt(res_001, "hi")
        self.assertEqual([r["fact"] for r in en_001["changed"]], [r["fact"] for r in hi_001["changed"]])
        self.assertGreater(len(en_001["changed"]), 0)

    def test_string_booleans_numeric_formats_units_and_invented_false(self) -> None:
        from decimal import Decimal

        promise = _reading({
            "passport_kept_by_employer": _fact("passport_kept_by_employer", "read", "False"),
            "basic_pay": _fact("basic_pay", "read", "2000-2200", None),
            "allowances": _fact("allowances", "read", Decimal("0.00"), "SAR/year"),
            "total_pay": _fact("total_pay", "read", "١٢٠٠", "SAR/month"),
            "days_off": _fact("days_off", "read", 1, "days/week"),
            "contract_length_months": _fact("contract_length_months", "read", 1, "months"),
            "probation_days": _fact("probation_days", "read", 1, "days"),
            "job_title": _fact("job_title", "read", "Electrician\nShift A"),
        })
        contract = _reading({
            "passport_kept_by_employer": _fact("passport_kept_by_employer", "read", "True"),
            "basic_pay": _fact("basic_pay", "read", 0, None),
            "allowances": _fact("allowances", "read", 500, "SAR/year"),
            "total_pay": _fact("total_pay", "read", 1500, "SAR/month"),
            "days_off": _fact("days_off", "read", 5, "working days/week"),
            "contract_length_months": _fact("contract_length_months", "read", 24, "months"),
            "probation_days": _fact("probation_days", "read", 90, "days"),
            "job_title": _fact("job_title", "read", "Cleaner"),
        })
        res = _result(promise, contract)
        res["invented"] = False
        # Exercise changed_line_plain (direction=None) directly.
        res["facts"] = [
            {**row, "change_direction": None} if row["fact"] == "job_title" else row  # type: ignore[misc]
            for row in res["facts"]
        ]
        en = build_receipt(res, "en")
        hi = build_receipt(res, "hi")

        self.assertIsNone(en["invented_notice"])
        by_en = {row["fact"]: row for row in en["changed"]}
        by_en_cv = {row["fact"]: row for row in en["could_not_verify"]}
        by_hi = {row["fact"]: row for row in hi["changed"]}
        self.assertEqual(by_en["passport_kept_by_employer"]["promised"], "No")
        self.assertEqual(by_en["passport_kept_by_employer"]["contract"], "Yes")
        self.assertEqual(by_hi["passport_kept_by_employer"]["promised"], "नहीं")
        self.assertEqual(by_hi["passport_kept_by_employer"]["contract"], "हाँ")
        self.assertEqual(by_en_cv["basic_pay"]["promised"], "2000-2200 (unit not recorded)")
        self.assertEqual(by_en_cv["basic_pay"]["contract"], "0 (unit not recorded)")
        self.assertEqual(by_en["allowances"]["promised"], "0 SAR/year")
        self.assertEqual(by_en["total_pay"]["promised"], "1,200 SAR/month")
        self.assertEqual(by_hi["total_pay"]["promised"], "1,200 SAR हर महीने")
        self.assertEqual(by_en["days_off"]["promised"], "1 day/week")
        self.assertEqual(by_en["days_off"]["contract"], "5 working days/week")
        self.assertEqual(by_en["contract_length_months"]["promised"], "1 month")
        self.assertEqual(by_en["probation_days"]["promised"], "1 day")
        self.assertNotIn("\n", by_en["job_title"]["promised"])

        # Non-http(s) URLs are rejected.
        res["warnings"] = [{
            "fact": "basic_pay",
            "indicator": "deception",
            "source": {"title": "Bad scheme", "url": "javascript:alert(1)", "quote": "q"},
        }]
        self.assertEqual(build_receipt(res, "en")["warning_signs"], [])

    def test_rule_differences_sorted_and_whatsapp_overflow_and_sources(self) -> None:
        base = _result(_reading(), _reading())
        # 7 changed items (>6), 6 warnings (>5), 6 rules (>5), 5 missing (>4), 5 unverified (>4).
        base["facts"] = [
            {
                "fact": name,
                "status": "changed",
                "promise": _fact(name, "read", 1, "days"),
                "contract": _fact(name, "read", 2, "days"),
                "change_direction": "worse",
            }
            for name in FACT_NAMES[:7]
        ] + [
            {
                "fact": name,
                "status": "missing",
                "promise": _fact(name, "read", 1, "days"),
                "contract": _fact(name, "not_stated"),
            }
            for name in FACT_NAMES[7:9]
        ]
        # Build 6 rule flags (unsorted; last should sort before first).
        base["rule_flags"] = [
            {
                "rule_id": f"RULE_{i}",
                "country": "SA",
                "fact": "probation_days" if i == 0 else "passport_kept_by_employer",
                "status": "differs_from_rule",
                "contract_says": f"val {i}",
                "rule_says": f"cap {i}.",
                "summary": f"summary {i}",
                "source": {
                    "title": f"Official Source {i}",
                    "url": f"https://example.org/rule/{i}",
                    "quote": "q",
                    "checked_date": "2026-12-19",
                },
            }
            for i in range(6)
        ]
        base["warnings"] = [
            {
                "fact": name,
                "indicator": "deception",
                "source": {
                    "title": f"ILO Source {i}",
                    "url": f"https://example.org/ilo/{i}",
                    "quote": "q",
                },
            }
            for i, name in enumerate(FACT_NAMES[:6])
        ]
        en = build_receipt(base, "en")
        hi = build_receipt(base, "hi")

        # Seriousness order places passport rule before probation rule.
        self.assertEqual(en["rule_differences"][-1]["rule_id"], "RULE_0")
        # Hindi rule line strips trailing '.' before '।'.
        self.assertNotIn(".।", hi["rule_differences"][0]["text"])
        # WhatsApp includes source titles, rule_says, and overflow notes.
        self.assertIn("Official Source 1", en["whatsapp_text"])
        self.assertIn("cap 1", en["whatsapp_text"])
        self.assertIn("ILO Source 0", en["whatsapp_text"])
        self.assertIn("...and 1 more items in full summary.", en["whatsapp_text"])
        self.assertIn("...और पूरे सारांश में 1 और बातें हैं।", hi["whatsapp_text"])

    def test_recruitment_fee_amount_is_never_dropped(self) -> None:
        base = {"basic_pay": _fact("basic_pay", "read", 1800, "SAR/month")}

        def fee(status: str, value=None, unit: str | None = None) -> DocumentReading:
            return _reading(base, extra_facts=[_fact("recruitment_fee_amount", status, value, unit)])

        # Under the published cap, so no rule line can stand in for the change.
        raised = _result(fee("read", 0, "INR"), fee("read", 20000, "INR"))
        for lang, shown in (("en", "No fee -> Contract 20,000 INR"), ("hi", "कोई फ़ीस नहीं -> अनुबंध 20,000 INR")):
            receipt = build_receipt(raised, lang)
            self.assertEqual([r["fact"] for r in receipt["changed"]], ["recruitment_fee_amount"])
            self.assertIn(shown, receipt["whatsapp_text"])
            self.assertIsNone(receipt["clean_note"])

        unverified = build_receipt(_result(_reading(base), fee("cannot_verify")), "en")
        self.assertEqual([r["fact"] for r in unverified["could_not_verify"]], ["recruitment_fee_amount"])
        self.assertIsNone(unverified["clean_note"])

        # Free text in a fee value is never echoed.
        text = build_receipt(_result(fee("read", "pay Mr Invented Agent", "INR"), _reading(base)), "en")
        self.assertNotIn("Invented Agent", json.dumps(text, ensure_ascii=False))

    def test_clean_note_needs_a_compared_term_and_no_contract_only_term(self) -> None:
        self.assertIsNone(build_receipt(_result(_reading(), _reading()), "en")["clean_note"])

        base = {"basic_pay": _fact("basic_pay", "read", 1800, "SAR/month")}
        added = {**base, "deductions_permitted": _fact("deductions_permitted", "read", True)}
        for lang, line in (("en", "Pay deductions: Only in contract (Yes)"), ("hi", "वेतन से कटौती: सिर्फ़ अनुबंध में (हाँ)")):
            receipt = build_receipt(_result(_reading(base), _reading(added)), lang)
            self.assertIsNone(receipt["clean_note"])
            self.assertIn(line, receipt["whatsapp_text"])

    def test_three_decimal_currency_is_not_rounded(self) -> None:
        promise = _reading({"basic_pay": _fact("basic_pay", "read", 120.125, "KWD/month")})
        contract = _reading({"basic_pay": _fact("basic_pay", "read", 120.005, "KWD/month")})
        row = build_receipt(_result(promise, contract), "en")["changed"][0]
        self.assertEqual((row["promised"], row["contract"]), ("120.125 KWD/month", "120.005 KWD/month"))

    def test_engine_wording_is_translated_and_promise_side_is_named(self) -> None:
        promise = _reading({
            "passport_kept_by_employer": _fact("passport_kept_by_employer", "read", "worker keeps passport"),
            "recruitment_fees_paid_by": _fact("recruitment_fees_paid_by", "read", "company"),
            "days_off": _fact("days_off", "read", 6, "working days per week"),
            "contract_length_months": _fact("contract_length_months", "read", "1 year"),
            "basic_pay": _fact("basic_pay", "read", 1800, "SAR/month"),
        })
        contract = _reading({
            "passport_kept_by_employer": _fact("passport_kept_by_employer", "read", "employer keeps passport"),
            "recruitment_fees_paid_by": _fact("recruitment_fees_paid_by", "read", "job seeker"),
            "days_off": _fact("days_off", "read", 7, "working days per week"),
            "contract_length_months": _fact("contract_length_months", "read", 2, "years"),
            "basic_pay": _fact("basic_pay", "read", 1800, "SAR/month"),
        })
        hi = build_receipt(_result(promise, contract), "hi")
        rows = {row["fact"]: (row["promised"], row["contract"]) for row in hi["changed"]}
        self.assertEqual(rows["passport_kept_by_employer"], ("नहीं", "हाँ"))
        self.assertEqual(rows["recruitment_fees_paid_by"], ("कंपनी", "मज़दूर"))
        self.assertEqual(rows["days_off"], ("हफ़्ते में 6 काम के दिन", "हफ़्ते में 7 काम के दिन"))
        self.assertEqual(rows["contract_length_months"], ("1 साल", "2 साल"))
        self.assertIn("भर्ती की फ़ीस मज़दूर देगा", " ".join(r["text"] for r in hi["rule_differences"]))

        over_cap = _result(
            _reading(extra_facts=[_fact("recruitment_fee_amount", "read", 50000, "INR")]), _reading(),
        )
        en_line = build_receipt(over_cap, "en")["rule_differences"][0]["text"]
        hi_line = build_receipt(over_cap, "hi")["rule_differences"][0]["text"]
        self.assertIn("Promise says 50,000 INR;", en_line)
        self.assertNotIn("Contract says", en_line)
        self.assertIn("वादा कहता है 50,000 INR;", hi_line)

    def test_every_published_rule_has_a_hindi_translation(self) -> None:
        rules = json.loads((REPO / "engine/corridor_rules.json").read_text(encoding="utf-8"))["rules"]
        hindi = _STRINGS["hi"]["rules"]
        self.assertEqual([r["id"] for r in rules if r["rule_says"] not in hindi], [])

    def test_in_kind_benefits_do_not_show_unit_not_recorded(self) -> None:
        cases = (
            ("free food", "Free food", "मुफ़्त खाना"),
            ("free transport", "Free transport", "मुफ़्त आने-जाने की सुविधा"),
            ("free food and housing", "Free food and housing", "मुफ़्त खाना और रहने की जगह"),
            ("Free meals and accommodation provided.", "Free food and housing", "मुफ़्त खाना और रहने की जगह"),
            (
                "free food, housing and transport",
                "Free food, housing and transport",
                "मुफ़्त खाना, रहने की जगह और आने-जाने की सुविधा",
            ),
        )
        for raw, en_expected, hi_expected in cases:
            with self.subTest(raw=raw):
                result = _result(
                    _reading({"allowances": _fact("allowances", "read", 500, "SAR/month")}),
                    _reading({"allowances": _fact("allowances", "read", raw)}),
                )
                en_row = build_receipt(result, "en")["changed"][0]
                hi_row = build_receipt(result, "hi")["changed"][0]
                self.assertEqual(en_row["contract"], en_expected)
                self.assertNotIn("unit not recorded", en_row["text"].lower())
                self.assertEqual(hi_row["contract"], hi_expected)
                self.assertNotIn("इकाई दर्ज नहीं", hi_row["text"])


if __name__ == "__main__":
    unittest.main()
