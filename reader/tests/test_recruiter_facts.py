"""Tests for the 3 optional recruiter facts (issues #42, #44)."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from reader.adapters import CallableAdapter, parse_model_json_response
from reader.pipeline import DocumentReaderPipeline
from reader.promise import read_promise
from reader.schema import ALL_FACT_NAMES, FACT_NAMES, RECRUITER_FACT_NAMES, RawFactExtraction
from reader.verifier import verify_dual_readings
from testset.recruiter_score import evaluate_promise_recruiter_testset, evaluate_recruiter_testset


def test_fact_name_tuples_preserve_existing_11() -> None:
    assert len(FACT_NAMES) == 11
    assert RECRUITER_FACT_NAMES == (
        "recruiting_agent_name",
        "recruiting_agent_license",
        "recruitment_fee_amount",
    )
    assert len(ALL_FACT_NAMES) == 14
    assert ALL_FACT_NAMES[:11] == FACT_NAMES


def test_verify_dual_readings_default_returns_only_11_facts() -> None:
    a = {name: RawFactExtraction(fact=name, status="not_stated") for name in ALL_FACT_NAMES}
    b = {name: RawFactExtraction(fact=name, status="not_stated") for name in ALL_FACT_NAMES}
    out = verify_dual_readings(a, b)
    assert [f.fact for f in out] == list(FACT_NAMES)


def test_verify_dual_readings_includes_recruiter_facts_when_requested() -> None:
    payload = {
        "facts": {
            "recruiting_agent_name": {
                "status": "read",
                "value": "INVENTED GulfBridge Recruiting",
                "unit": None,
                "source_text": "Agent: INVENTED GulfBridge Recruiting",
                "page": 1,
            },
            "recruiting_agent_license": {
                "status": "read",
                "value": "INV-B-0123/MUM/PER/1000+/5/9999/2026",
                "unit": None,
                "source_text": "Lic: INV-B-0123/MUM/PER/1000+/5/9999/2026",
                "page": 1,
            },
            "recruitment_fee_amount": {
                "status": "read",
                "value": 30000,
                "unit": "INR",
                "source_text": "Fee: INR 30,000",
                "page": 1,
            },
        }
    }
    parsed = parse_model_json_response(json.dumps(payload))
    verified = verify_dual_readings(parsed, parsed, include_recruiter_facts=True)
    assert len(verified) == 14
    by_name = {f.fact: f for f in verified}
    assert by_name["recruiting_agent_name"].status == "read"
    assert by_name["recruiting_agent_license"].value == "INV-B-0123/MUM/PER/1000+/5/9999/2026"
    assert by_name["recruitment_fee_amount"].value == 30000
    assert by_name["recruitment_fee_amount"].unit == "INR"


def test_license_normalization_and_fee_currency_mismatch() -> None:
    a = parse_model_json_response(
        json.dumps(
            {
                "facts": {
                    "recruiting_agent_license": {
                        "status": "read",
                        "value": "B-0123/MUM/2024",
                        "unit": None,
                        "source_text": "Lic: B-0123/MUM/2024",
                        "page": 1,
                    },
                    "recruitment_fee_amount": {
                        "status": "read",
                        "value": 30000,
                        "unit": "INR",
                        "source_text": "Fee: INR 30,000",
                        "page": 1,
                    },
                }
            }
        )
    )
    b = parse_model_json_response(
        json.dumps(
            {
                "facts": {
                    "recruiting_agent_license": {
                        "status": "read",
                        "value": "b0123mum2024",
                        "unit": None,
                        "source_text": "Lic: b0123mum2024",
                        "page": 1,
                    },
                    "recruitment_fee_amount": {
                        "status": "read",
                        "value": 30000,
                        "unit": "SAR",
                        "source_text": "Fee: SAR 30,000",
                        "page": 1,
                    },
                }
            }
        )
    )
    by_name = {f.fact: f for f in verify_dual_readings(a, b, include_recruiter_facts=True)}
    assert by_name["recruiting_agent_license"].status == "read"
    assert by_name["recruiting_agent_license"].value == "B-0123/MUM/2024"
    assert by_name["recruitment_fee_amount"].status == "cannot_verify"


def test_license_arabic_digits_match_and_digit_mismatch_warns() -> None:
    a = parse_model_json_response(
        json.dumps(
            {
                "facts": {
                    "recruiting_agent_license": {
                        "status": "read",
                        "value": "INV-B-٠١٢٣/MUM/2024",
                        "unit": None,
                        "source_text": "الترخيص: INV-B-٠١٢٣/MUM/2024",
                        "page": 1,
                    }
                }
            }
        )
    )
    b_match = parse_model_json_response(
        json.dumps(
            {
                "facts": {
                    "recruiting_agent_license": {
                        "status": "read",
                        "value": "INV B 0123 MUM 2024",
                        "unit": None,
                        "source_text": "Lic: INV B 0123 MUM 2024",
                        "page": 1,
                    }
                }
            }
        )
    )
    b_wrong = parse_model_json_response(
        json.dumps(
            {
                "facts": {
                    "recruiting_agent_license": {
                        "status": "read",
                        "value": "INV-B-0124/MUM/2024",
                        "unit": None,
                        "source_text": "Lic: INV-B-0124/MUM/2024",
                        "page": 1,
                    }
                }
            }
        )
    )
    ok = {f.fact: f for f in verify_dual_readings(a, b_match, include_recruiter_facts=True)}
    assert ok["recruiting_agent_license"].status == "read"
    bad = {f.fact: f for f in verify_dual_readings(a, b_wrong, include_recruiter_facts=True)}
    assert bad["recruiting_agent_license"].status == "cannot_verify"


def test_recruitment_fee_quote_grounding_and_salary_currency_confusion() -> None:
    hallucinated = parse_model_json_response(
        json.dumps(
            {
                "facts": {
                    "recruitment_fee_amount": {
                        "status": "read",
                        "value": 80000,
                        "unit": "INR",
                        "source_text": "Fee: INR 50,000",
                        "page": 1,
                    }
                }
            }
        )
    )
    res_h = {f.fact: f for f in verify_dual_readings(hallucinated, hallucinated, include_recruiter_facts=True)}
    assert res_h["recruitment_fee_amount"].status == "cannot_verify"

    confused = parse_model_json_response(
        json.dumps(
            {
                "facts": {
                    "recruitment_fee_amount": {
                        "status": "read",
                        "value": 1800,
                        "unit": "INR",
                        "source_text": "Salary 1800 SAR/month; agent fee INR 65,000",
                        "page": 1,
                    }
                }
            }
        )
    )
    res_c = {f.fact: f for f in verify_dual_readings(confused, confused, include_recruiter_facts=True)}
    assert res_c["recruitment_fee_amount"].status == "cannot_verify"

    words = parse_model_json_response(
        json.dumps(
            {
                "facts": {
                    "recruitment_fee_amount": {
                        "status": "read",
                        "value": 75000,
                        "unit": "INR",
                        "source_text": "Rupees Seventy Five Thousand only",
                        "page": 1,
                    }
                }
            }
        )
    )
    res_w = {f.fact: f for f in verify_dual_readings(words, words, include_recruiter_facts=True)}
    assert res_w["recruitment_fee_amount"].status == "read"
    assert res_w["recruitment_fee_amount"].value == 75000
    assert res_w["recruitment_fee_amount"].unit == "INR"


def test_promise_zero_fee_traps_and_percent() -> None:
    def _verify_single(quote: str, val: object, unit: str | None = None, corpus: str | None = None):
        raw = parse_model_json_response(
            json.dumps(
                {
                    "facts": {
                        "recruitment_fee_amount": {
                            "status": "read",
                            "value": val,
                            "unit": unit,
                            "source_text": quote,
                            "page": 1,
                        }
                    }
                }
            )
        )
        return {
            f.fact: f
            for f in verify_dual_readings(
                raw,
                raw,
                promise_mode=True,
                source_text_corpus=corpus,
                include_recruiter_facts=True,
            )
        }["recruitment_fee_amount"]

    assert _verify_single("100% free visa, no agent fee", 0).status == "read"
    assert _verify_single("100% free visa, no agent fee", 0).value == 0
    assert _verify_single("koi paisa nahi lagega", 0).status == "read"
    assert _verify_single("Free visa! Only pay INR 15,000 for medical and ticket", 0).status == "cannot_verify"
    assert _verify_single("Free visa! Only pay INR 15,000 for medical and ticket", 15000, "INR").status == "read"
    assert _verify_single("Not free visa — fee applies", 0).status == "cannot_verify"
    assert _verify_single("Agent fee INR 50k-60k lagega", 50000, "INR").status == "cannot_verify"
    assert _verify_single("Agent fee INR 50k-60k lagega", "50000-60000", "INR").status == "read"


def test_pipeline_and_promise_expose_include_recruiter_facts(tmp_path: Path) -> None:
    img_path = tmp_path / "doc.png"
    Image.new("RGB", (900, 1200), (245, 245, 245)).save(img_path)

    small_img = tmp_path / "tiny.png"
    Image.new("RGB", (200, 200), (245, 245, 245)).save(small_img)

    def _fn(_pages, _mode, _lang):
        return parse_model_json_response(
            json.dumps(
                {
                    "facts": {
                        "recruiting_agent_name": {
                            "status": "read",
                            "value": "INVENTED Test Agency",
                            "unit": None,
                            "source_text": "Agent: INVENTED Test Agency",
                            "page": 1,
                        },
                        "recruitment_fee_amount": {
                            "status": "read",
                            "value": 0,
                            "unit": None,
                            "source_text": "Free visa, no agent fee",
                            "page": 1,
                        },
                    }
                }
            )
        )

    adapter_a = CallableAdapter(_fn, family="gemini", model_id="fake-a")
    adapter_b = CallableAdapter(_fn, family="claude", model_id="fake-b")

    default_pipe = DocumentReaderPipeline(adapter_a, adapter_b)
    assert len(default_pipe.read(img_path).facts) == 11
    assert len(default_pipe.read(img_path, include_recruiter_facts=True).facts) == 14
    assert len(default_pipe.read(small_img, include_recruiter_facts=True).facts) == 14

    opt_in_pipe = DocumentReaderPipeline(adapter_a, adapter_b, include_recruiter_facts=True)
    res_opt = opt_in_pipe.read(img_path)
    assert len(res_opt.facts) == 14
    assert res_opt.fact_map()["recruiting_agent_name"].value == "INVENTED Test Agency"

    promise_default = read_promise(
        text="Free visa, no agent fee",
        adapter_a=adapter_a,
        adapter_b=adapter_b,
    )
    assert len(promise_default.facts) == 11

    promise_opt = read_promise(
        text="Free visa, no agent fee",
        adapter_a=adapter_a,
        adapter_b=adapter_b,
        include_recruiter_facts=True,
    )
    assert len(promise_opt.facts) == 14
    assert promise_opt.fact_map()["recruitment_fee_amount"].status == "read"
    assert promise_opt.fact_map()["recruitment_fee_amount"].value == 0


def test_recruiter_testset_scores_18_contract_and_14_promise_cases_cleanly() -> None:
    by_fact, total, case_count = evaluate_recruiter_testset()
    assert case_count >= 16
    assert total.total == case_count * 3
    assert total.wrong_without_warning == 0
    assert total.exact_match == total.total
    assert set(by_fact.keys()) == set(RECRUITER_FACT_NAMES)

    p_by_fact, p_total, p_case_count = evaluate_promise_recruiter_testset()
    assert p_case_count >= 12
    assert p_total.wrong_without_warning == 0
    assert p_total.exact_match == p_total.total
    assert "recruitment_fee_amount" in p_by_fact
