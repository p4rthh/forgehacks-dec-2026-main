"""Tests for reader/promise.py and all promise language patterns (issue #18)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
import pytest

from reader.adapters import CallableAdapter
from reader.arabic import extract_promise_numbers, parse_approx_value, parse_range_value
from reader.promise import clean_chat_noise, read_promise
from reader.schema import FACT_NAMES, RawFactExtraction


def _empty(overrides: dict[str, RawFactExtraction] | None = None) -> dict[str, RawFactExtraction]:
    base = {name: RawFactExtraction(fact=name, status="not_stated") for name in FACT_NAMES}
    if overrides:
        base.update(overrides)
    return base


def _pair(facts_a: dict[str, RawFactExtraction], facts_b: dict[str, RawFactExtraction] | None = None):
    b = facts_a if facts_b is None else facts_b
    return (
        CallableAdapter(lambda pages, mode, lang: facts_a, family="gemini", model_id="g-test"),
        CallableAdapter(lambda pages, mode, lang: b, family="claude", model_id="c-test"),
    )


def test_read_promise_validates_exactly_one_input_and_distinct_families(tmp_path: Path) -> None:
    a, b = _pair(_empty())
    with pytest.raises(ValueError, match="Exactly one"):
        read_promise(adapter_a=a, adapter_b=b)
    with pytest.raises(ValueError, match="Exactly one"):
        read_promise(text="Salary 1500 SAR", path=tmp_path / "p.png", adapter_a=a, adapter_b=b)
    with pytest.raises(ValueError, match="empty"):
        read_promise(text="   ", adapter_a=a, adapter_b=b)
    same_family = CallableAdapter(lambda pages, mode, lang: _empty(), family="gemini", model_id="g2")
    with pytest.raises(ValueError, match="different model families"):
        read_promise(text="Salary 1500 SAR", adapter_a=a, adapter_b=same_family)


def test_promise_hinglish_devanagari_and_k_shorthand() -> None:
    assert extract_promise_numbers("Salary dedh hazaar riyal, bonus 1.5k, Devanagari १५००") == [1500]
    assert extract_promise_numbers("fees assi hazaar lagega") == [80000]

    a_facts = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", "dedh hazaar", "SAR/month", "Salary dedh hazaar riyal", 1),
            "allowances": RawFactExtraction("allowances", "read", "१५००", "SAR/month", "भत्ता १५०० ريال", 1),
            "total_pay": RawFactExtraction("total_pay", "read", "1.5k", "SAR/month", "Total 1.5k SAR/month", 1),
        }
    )
    b_facts = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", 1500, "SAR/month", "Salary dedh hazaar riyal", 1),
            "allowances": RawFactExtraction("allowances", "read", 1500, "SAR/month", "भत्ता १५०० ريال", 1),
            "total_pay": RawFactExtraction("total_pay", "read", 1500, "SAR/month", "Total 1.5k SAR/month", 1),
        }
    )
    a, b = _pair(a_facts, b_facts)
    reading = read_promise(
        text="Salary dedh hazaar riyal\nभत्ता १५०० ريال\nTotal 1.5k SAR/month",
        adapter_a=a,
        adapter_b=b,
    )
    fmap = reading.fact_map()
    assert fmap["basic_pay"].status == "read"
    assert fmap["basic_pay"].value == 1500
    assert fmap["allowances"].value == 1500
    assert fmap["total_pay"].value == 1500


def test_promise_ranges_keep_both_ends_and_refuse_single_end() -> None:
    assert parse_range_value("1500-1800") == "1500-1800"
    assert parse_range_value("1.5k to 1.8k") == "1500-1800"

    both_ok = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", "1500-1800", "SAR/month", "Salary 1500-1800 riyal", 1),
        }
    )
    a, b = _pair(both_ok)
    reading = read_promise(text="Salary 1500-1800 riyal", adapter_a=a, adapter_b=b)
    assert reading.fact_map()["basic_pay"].status == "read"
    assert reading.fact_map()["basic_pay"].value == "1500-1800"

    # Picking just one endpoint (1500) from a stated range must be refused (cannot_verify).
    picked_one = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", 1500, "SAR/month", "Salary 1500-1800 riyal", 1),
        }
    )
    a2, b2 = _pair(picked_one)
    refused = read_promise(text="Salary 1500-1800 riyal", adapter_a=a2, adapter_b=b2)
    assert refused.fact_map()["basic_pay"].status == "cannot_verify"


def test_promise_approx_and_around_preserved_and_stripping_refused() -> None:
    assert parse_approx_value("approx 1500") == "approx 1500"
    assert parse_approx_value("around 1.5k") == "approx 1500"

    approx_ok = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", "approx 1500", "SAR/month", "Pay around 1500 SAR", 1),
        }
    )
    a, b = _pair(approx_ok)
    reading = read_promise(text="Pay around 1500 SAR", adapter_a=a, adapter_b=b)
    assert reading.fact_map()["basic_pay"].status == "read"
    assert reading.fact_map()["basic_pay"].value == "approx 1500"

    # Stripping "approx"/"around" to pretend it is a firm 1500 must be refused.
    stripped = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", 1500, "SAR/month", "Pay approx 1500 SAR", 1),
        }
    )
    a2, b2 = _pair(stripped)
    refused = read_promise(text="Pay approx 1500 SAR", adapter_a=a2, adapter_b=b2)
    assert refused.fact_map()["basic_pay"].status == "cannot_verify"


def test_promise_vague_claims_become_not_stated() -> None:
    vague = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", "good salary", "SAR/month", "Best company, good salary", 1),
            "allowances": RawFactExtraction("allowances", "read", 500, "SAR/month", "Handsome package in best company", 1),
        }
    )
    a, b = _pair(vague)
    reading = read_promise(text="Best company, good salary. Handsome package in best company.", adapter_a=a, adapter_b=b)
    fmap = reading.fact_map()
    assert fmap["basic_pay"].status == "not_stated"
    assert fmap["basic_pay"].value is None
    assert fmap["allowances"].status == "not_stated"
    assert fmap["allowances"].value is None


def test_promise_free_food_alone_refuses_free_housing() -> None:
    for quote in (
        "Free food.",
        "Free food. Accommodation is paid by the worker.",
        "Food and stay cost 400 SAR.",
        "No free accommodation.",
    ):
        food_only = _empty(
            {
                "allowances": RawFactExtraction("allowances", "read", "free housing", None, quote, 1),
            }
        )
        a, b = _pair(food_only)
        res = read_promise(text=quote, adapter_a=a, adapter_b=b).fact_map()["allowances"]
        assert res.status == "cannot_verify", f"Expected cannot_verify for {quote!r}"
        assert res.value is None

    # Explicit no-cost phrasing must still verify as free housing.
    ok_quote = "Housing provided at no cost."
    ok_housing = _empty(
        {
            "allowances": RawFactExtraction("allowances", "read", "free housing", None, ok_quote, 1),
        }
    )
    a_ok, b_ok = _pair(ok_housing)
    res_ok = read_promise(text=ok_quote, adapter_a=a_ok, adapter_b=b_ok).fact_map()["allowances"]
    assert res_ok.status == "read"
    assert res_ok.value == "free housing"


def test_promise_free_food_stay_duty_8_hr_and_overtime_extra() -> None:
    facts = _empty(
        {
            "allowances": RawFactExtraction("allowances", "read", "free food & stay", None, "free food & stay", 1),
            "daily_hours": RawFactExtraction("daily_hours", "read", 8, "hours/day", "duty 8 hr, overtime extra", 1),
        }
    )
    a, b = _pair(facts)
    reading = read_promise(text="duty 8 hr, overtime extra, free food & stay", adapter_a=a, adapter_b=b)
    fmap = reading.fact_map()
    assert fmap["allowances"].status == "read"
    assert fmap["allowances"].value == "free housing"
    assert fmap["allowances"].unit is None
    assert fmap["daily_hours"].status == "read"
    assert fmap["daily_hours"].value == 8
    assert fmap["daily_hours"].unit == "hours/day"

    # Non-daily period still refused in promise mode.
    bad_hours = _empty({"daily_hours": RawFactExtraction("daily_hours", "read", 8, "hours/day", "8 hours per month", 1)})
    a2, b2 = _pair(bad_hours)
    assert read_promise(text="8 hours per month", adapter_a=a2, adapter_b=b2).fact_map()["daily_hours"].status == "cannot_verify"


def test_promise_inr_beside_gulf_keeps_gulf_currency() -> None:
    gulf_only = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", 1500, "SAR/month", "1500 SAR (Rs 35,000)", 1),
        }
    )
    a, b = _pair(gulf_only)
    reading = read_promise(text="1500 SAR (Rs 35,000)", adapter_a=a, adapter_b=b)
    pay = reading.fact_map()["basic_pay"]
    assert pay.status == "read"
    assert pay.value == 1500
    assert pay.unit == "SAR/month"

    # If one model extracts INR instead of SAR, disagreement becomes cannot_verify.
    inr_side = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", 35000, "INR/month", "1500 SAR (Rs 35,000)", 1),
        }
    )
    a2, b2 = _pair(gulf_only, inr_side)
    assert read_promise(text="1500 SAR (Rs 35,000)", adapter_a=a2, adapter_b=b2).fact_map()["basic_pay"].status == "cannot_verify"


def test_promise_currency_binding_refuses_inr_as_sar() -> None:
    for quote in ("Salary 1500 SAR (Rs 35000).", "Salary 1500 SAR 35000 INR."):
        wrong_currency_num = _empty(
            {
                "basic_pay": RawFactExtraction("basic_pay", "read", 35000, "SAR/month", quote, 1),
            }
        )
        a, b = _pair(wrong_currency_num)
        res = read_promise(text=quote, adapter_a=a, adapter_b=b).fact_map()["basic_pay"]
        assert res.status == "cannot_verify", f"Expected cannot_verify for {quote!r}"
        assert res.value is None

    # Multi-word Arabic QAR ("ريال قطري") must verify as QAR/month and refuse SAR/month.
    qar_quote = "Salary 1500 ريال قطري."
    qar_ok = _empty({"basic_pay": RawFactExtraction("basic_pay", "read", 1500, "QAR/month", qar_quote, 1)})
    a_q, b_q = _pair(qar_ok)
    assert read_promise(text=qar_quote, adapter_a=a_q, adapter_b=b_q).fact_map()["basic_pay"].status == "read"

    sar_wrong = _empty({"basic_pay": RawFactExtraction("basic_pay", "read", 1500, "SAR/month", qar_quote, 1)})
    a_s, b_s = _pair(sar_wrong)
    assert read_promise(text=qar_quote, adapter_a=a_s, adapter_b=b_s).fact_map()["basic_pay"].status == "cannot_verify"


def test_promise_pasted_text_refuses_fabricated_quote() -> None:
    fabricated = _empty(
        {
            "basic_pay": RawFactExtraction("basic_pay", "read", 2000, "AED/month", "Salary is 2000 AED/month.", 1),
        }
    )
    a, b = _pair(fabricated)
    res = read_promise(text="Job is driver.", adapter_a=a, adapter_b=b).fact_map()["basic_pay"]
    assert res.status == "cannot_verify"
    assert res.value is None


def test_promise_pasted_text_refuses_partial_numbers_and_cropped_negation() -> None:
    # Partial numeric span ("1500 SAR" inside "Salary 21500 SAR.", or "500 SAR" inside "Salary 5,500 SAR.") must be refused.
    for full_text, sub_quote, val in (
        ("Salary 21500 SAR.", "1500 SAR", 1500),
        ("Salary 5,500 SAR.", "500 SAR", 500),
    ):
        partial = _empty(
            {
                "basic_pay": RawFactExtraction("basic_pay", "read", val, "SAR/month", sub_quote, 1),
            }
        )
        a1, b1 = _pair(partial)
        res1 = read_promise(text=full_text, adapter_a=a1, adapter_b=b1).fact_map()["basic_pay"]
        assert res1.status == "cannot_verify", f"Expected cannot_verify for {sub_quote!r} in {full_text!r}"

    # Cropping negation ("free accommodation." from "No free accommodation.") must be refused.
    cropped_neg = _empty(
        {
            "allowances": RawFactExtraction("allowances", "read", "free housing", None, "free accommodation.", 1),
        }
    )
    a2, b2 = _pair(cropped_neg)
    res2 = read_promise(text="No free accommodation.", adapter_a=a2, adapter_b=b2).fact_map()["allowances"]
    assert res2.status == "cannot_verify"


def test_promise_worker_paid_fees_lagega() -> None:
    fees = _empty(
        {
            "recruitment_fees_paid_by": RawFactExtraction(
                "recruitment_fees_paid_by", "read", "worker", None, "fees 80,000 lagega", 1
            ),
        }
    )
    a, b = _pair(fees)
    reading = read_promise(text="fees 80,000 lagega", adapter_a=a, adapter_b=b)
    rf = reading.fact_map()["recruitment_fees_paid_by"]
    assert rf.status == "read"
    assert rf.value == "worker"


def test_promise_chat_noise_emojis_timestamps_forwarded_multimessage() -> None:
    raw_chat = (
        "[12/14/26, 9:42 PM] +91 90000 00001: Forwarded\n"
        "Salam bhai ✈️\n"
        "Forwarded many times\n"
        "[12/14/26, 9:43 PM] +91 90000 00001: Duty 8 hr daily 💰, Friday off ✅\n"
    )
    cleaned = clean_chat_noise(raw_chat)
    assert "Forwarded" not in cleaned
    assert "9:42 PM" not in cleaned
    assert "Duty 8 hr daily" in cleaned

    seen_texts: list[str] = []

    def _capture(pages, mode, lang):
        seen_texts.append(pages[0].text or "")
        return _empty(
            {
                "daily_hours": RawFactExtraction("daily_hours", "read", 8, "hours/day", "Duty 8 hr daily 💰", 1),
                "days_off": RawFactExtraction("days_off", "read", 1, "days/week", "1 day off per week", 1),
            }
        )

    reading = read_promise(
        text=raw_chat + "1 day off per week",
        adapter_a=CallableAdapter(_capture, family="gemini", model_id="g"),
        adapter_b=CallableAdapter(_capture, family="claude", model_id="c"),
    )
    assert len(seen_texts) == 2
    assert "document_path" not in reading.to_dict()
    assert reading.page_count == 1
    assert reading.quality.needs_retake is False
    assert reading.fact_map()["daily_hours"].value == 8


def test_promise_screenshot_and_poster_quality_checks(tmp_path: Path) -> None:
    low = tmp_path / "low_wa.png"
    Image.new("RGB", (600, 800), color=(230, 230, 230)).save(low)
    a, b = _pair(_empty())
    low_res = read_promise(path=low, adapter_a=a, adapter_b=b)
    assert low_res.quality.needs_retake is True
    assert any(i.code == "low_resolution" for i in low_res.quality.issues)

    glare = tmp_path / "glare_poster.png"
    img = Image.new("RGB", (1000, 1200), color=(190, 185, 175))
    draw = ImageDraw.Draw(img)
    draw.ellipse((250, 300, 700, 650), fill=(255, 255, 255))
    img.save(glare)
    glare_res = read_promise(path=glare, adapter_a=a, adapter_b=b)
    assert glare_res.quality.needs_retake is True
    assert any(i.code == "glare_detected" for i in glare_res.quality.issues)


def test_promise_hindi_devanagari_daily_hours() -> None:
    facts = _empty()
    facts["daily_hours"] = RawFactExtraction("daily_hours", "read", 8, "hours/day", "ड्यूटी ८ घंटे रोज", 1)
    a, b = _pair(facts)
    res = read_promise(text="ड्यूटी ८ घंटे रोज\n1 day off per week", adapter_a=a, adapter_b=b)
    assert res.fact_map()["daily_hours"].status == "read"
    assert res.fact_map()["daily_hours"].value == 8
    assert res.fact_map()["daily_hours"].unit == "hours/day"


def test_read_promise_skips_model_calls_when_photo_needs_retake(tmp_path: Path) -> None:
    dark = Image.new("RGB", (1000, 1400), color=(48, 46, 44))
    dark_path = tmp_path / "dark_wa.png"
    dark.save(dark_path)

    def _never_call(pages, mode, lang):
        raise AssertionError("Model adapter must not run on bad photo retake")

    res = read_promise(
        path=dark_path,
        adapter_a=CallableAdapter(_never_call, family="gemini", model_id="g"),
        adapter_b=CallableAdapter(_never_call, family="claude", model_id="c"),
    )
    assert res.quality.needs_retake is True
    assert any(i.details.get("reason") == "too_dark" for i in res.quality.issues)
    assert all(fact.status == "cannot_verify" for fact in res.facts)


def test_read_promise_dark_mode_wa_passes_and_blurred_in_viewer_skips_models(tmp_path: Path) -> None:
    wa = Image.new("RGB", (1080, 1920), color=(17, 27, 33))
    wa_draw = ImageDraw.Draw(wa)
    wa_draw.rounded_rectangle([(80, 220), (960, 1600)], radius=24, fill=(32, 44, 51))
    for y in range(280, 1520, 34):
        wa_draw.line([(120, y), (900, y)], fill=(245, 245, 245), width=3)
    wa_path = tmp_path / "dark_mode_wa.png"
    wa.save(wa_path)

    facts = _empty(
        {
            "daily_hours": RawFactExtraction("daily_hours", "read", 8, "hours/day", "Duty 8 hr daily", 1),
            "days_off": RawFactExtraction("days_off", "read", 1, "days/week", "1 day off per week", 1),
        }
    )
    a, b = _pair(facts)
    ok_res = read_promise(path=wa_path, adapter_a=a, adapter_b=b)
    assert ok_res.quality.needs_retake is False, ok_res.quality.issues
    assert ok_res.fact_map()["daily_hours"].status == "read"
    assert ok_res.fact_map()["daily_hours"].value == 8

    viewer_blur = Image.new("RGB", (1200, 1800), (18, 20, 24))
    vb_draw = ImageDraw.Draw(viewer_blur)
    vb_draw.rectangle([(60, 120), (1140, 1680)], fill=(240, 238, 234))
    for y in range(200, 1520, 22):
        vb_draw.line([(120, y), (1080, y)], fill=(30, 30, 30), width=3)
    inner = viewer_blur.crop((60, 120, 1140, 1680)).filter(ImageFilter.GaussianBlur(radius=4.5))
    viewer_blur.paste(inner, (60, 120))
    vb_draw.rectangle([(0, 0), (1200, 80)], fill=(28, 30, 36))
    vb_draw.line([(40, 40), (120, 40)], fill=(240, 240, 240), width=4)
    vb_path = tmp_path / "viewer_blur.png"
    viewer_blur.save(vb_path)

    def _never_call(pages, mode, lang):
        raise AssertionError("Model adapter must not run on blurred phone-viewer retake")

    bad_res = read_promise(
        path=vb_path,
        adapter_a=CallableAdapter(_never_call, family="gemini", model_id="g"),
        adapter_b=CallableAdapter(_never_call, family="claude", model_id="c"),
    )
    assert bad_res.quality.needs_retake is True
    assert any(i.details.get("reason") == "blurry" for i in bad_res.quality.issues)
    assert all(fact.status == "cannot_verify" for fact in bad_res.facts)
