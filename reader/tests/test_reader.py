"""Unit tests for reader/ preprocessing, Arabic normalization, adapters, and dual-reading verification."""

from __future__ import annotations

import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
import pymupdf
import pytest

from reader.adapters import (
    DEFAULT_ADAPTION_BASE_URL,
    AnthropicVisionAdapter,
    CallableAdapter,
    GeminiVisionAdapter,
    OpenAICompatibleVisionAdapter,
    extract_anthropic_text_blocks,
    parse_model_json_response,
)
from reader.cli import _build_adapter
from reader.arabic import normalize_arabic_digits, normalize_unit, parse_number
from reader.env import get_backend_api_key
from reader.pipeline import DocumentReaderPipeline
from reader.preprocess import PageImage, check_page_quality, load_document_pages
from reader.schema import FACT_NAMES, RawFactExtraction
from reader.verifier import verify_dual_readings


def _make_full_facts(overrides: dict[str, RawFactExtraction] | None = None) -> dict[str, RawFactExtraction]:
    base = {name: RawFactExtraction(fact=name, status="not_stated") for name in FACT_NAMES}
    if overrides:
        base.update(overrides)
    return base


def test_arabic_digits_units_and_strict_number_parsing() -> None:
    assert normalize_arabic_digits("١٢٠٠ ريال") == "1200 ريال"
    assert parse_number("١٬٥٠٠٫٥٠") == 1500.5
    assert parse_number("١٬٢٠٠") == 1200
    assert parse_number("1,200") == 1200
    assert parse_number("٨") == 8
    # Review fix #10: refuse ambiguous formats instead of guessing.
    assert parse_number("1,5") is None
    assert parse_number("1 200") is None
    assert normalize_unit("ر.س / شهرياً") == "SAR/month"
    assert normalize_unit("د.إ / شهر") == "AED/month"
    assert normalize_unit("AED/monthly") == "AED/month"


def test_schedule_slash_unit_normalization() -> None:
    assert normalize_unit("day/week") == "days/week"
    assert normalize_unit("h/day") == "hours/day"
    assert normalize_unit("hours/week") == "hours/week"
    assert normalize_unit("working days per week") == "working days/week"


def test_quote_grounding_numeric_in_quote_and_header_guard() -> None:
    a = _make_full_facts(
        {
            "basic_pay": RawFactExtraction(
                fact="basic_pay",
                status="read",
                value="١٢٠٠",
                unit="SAR/month",
                source_text="",  # no quote in either reading -> cannot_verify
                page=1,
            ),
            "allowances": RawFactExtraction(
                fact="allowances",
                status="read",
                value=400,
                unit="SAR/month",
                source_text="بدل السكن حسب العقد",  # missing number 400 in quote -> cannot_verify
                page=1,
            ),
            "job_title": RawFactExtraction(
                fact="job_title",
                status="read",
                value="Unified Employment Contract",
                source_text="عقد عمل موحد",
                page=1,
                from_header=False,
            ),
            "deductions_permitted": RawFactExtraction(
                fact="deductions_permitted",
                status="read",
                value=True,
                source_text="Deductions only for documented advance repayment",
                page=2,
                conditional_only=True,
            ),
        }
    )
    b = _make_full_facts(
        {
            "basic_pay": RawFactExtraction(
                fact="basic_pay",
                status="read",
                value=1200,
                unit="SAR/month",
                source_text="",
                page=1,
            ),
            "allowances": RawFactExtraction(
                fact="allowances",
                status="read",
                value=400,
                unit="SAR/month",
                source_text="بدل السكن ٤٠٠ ريال",
                page=1,
            ),
            "job_title": RawFactExtraction(
                fact="job_title",
                status="read",
                value="Unified Employment Contract",
                source_text="Unified Employment Contract",
                page=1,
                from_header=True,
            ),
            "deductions_permitted": RawFactExtraction(
                fact="deductions_permitted",
                status="read",
                value=True,
                source_text="Deductions only for documented advance repayment",
                page=2,
                conditional_only=True,
            ),
        }
    )

    verified = {f.fact: f for f in verify_dual_readings(a, b)}
    # Neither model said "not stated", so the term is not reported as absent (product rule 3).
    assert verified["basic_pay"].status == "cannot_verify"
    assert verified["basic_pay"].value is None
    assert verified["allowances"].status == "cannot_verify"
    assert verified["job_title"].status == "not_stated"
    assert verified["deductions_permitted"].status == "read"
    assert verified["deductions_permitted"].value == "conditional"


def test_weekly_hours_and_working_days_grounding_preserved() -> None:
    # 1. Codex repro 1: untyped quote division ("8 hours per day for 2 days" -> 4 h/day) must be refused.
    #    Also "8 hours per day for 6 days" -> days_off=1 must be refused (not working-days-per-week).
    bad_a = _make_full_facts(
        {
            "daily_hours": RawFactExtraction(
                fact="daily_hours",
                status="read",
                value=4,
                unit="hours/day",
                source_text="8 hours per day for 2 days",
                page=1,
            ),
            "days_off": RawFactExtraction(
                fact="days_off",
                status="read",
                value=1,
                unit="days/week",
                source_text="8 hours per day for 6 days",
                page=1,
            ),
        }
    )
    bad_verified = {f.fact: f for f in verify_dual_readings(bad_a, bad_a)}
    assert bad_verified["daily_hours"].status == "cannot_verify"
    assert bad_verified["days_off"].status == "cannot_verify"


def test_schedule_unit_binding_rejects_wrong_term_and_bounds() -> None:
    # "48 hours per week over 6 working days" must NOT verify daily_hours=6; out-of-bounds must also refuse.
    cases = [
        RawFactExtraction("daily_hours", "read", 6, "hours/week", "48 hours per week over 6 working days per week", 1),
        RawFactExtraction("daily_hours", "read", 6, "hours/day", "48 hours over 6 working days", 1),
        RawFactExtraction("daily_hours", "read", 25, "hours/day", "25 hours per day", 1),
        RawFactExtraction("daily_hours", "read", 170, "hours/week", "170 hours per week", 1),
        RawFactExtraction("days_off", "read", 8, "days/week", "8 days off per week", 1),
    ]
    for bad_fact in cases:
        bundle = _make_full_facts({bad_fact.fact: bad_fact})
        res = {f.fact: f for f in verify_dual_readings(bundle, bundle)}
        assert res[bad_fact.fact].status == "cannot_verify", f"Expected cannot_verify for {bad_fact}"


def test_days_off_refuses_working_days_count_as_days_off() -> None:
    # "6 working days per week" and "works 6 days/week" must NOT verify as days_off=6 days/week.
    for quote in ("6 working days per week", "works 6 days/week"):
        bundle = _make_full_facts(
            {
                "days_off": RawFactExtraction("days_off", "read", 6, "days/week", quote, 1),
            }
        )
        res = {f.fact: f for f in verify_dual_readings(bundle, bundle)}
        assert res["days_off"].status == "cannot_verify", f"Expected cannot_verify for {quote!r}"


def test_days_off_refuses_non_weekly_period_per_month() -> None:
    for quote in ("2 days off per month", "days off: 2 per month", "Working days: 6 this month"):
        bundle = _make_full_facts(
            {
                "days_off": RawFactExtraction("days_off", "read", 2, "days/week", quote, 1),
            }
        )
        res = {f.fact: f for f in verify_dual_readings(bundle, bundle)}
        assert res["days_off"].status == "cannot_verify", f"Expected cannot_verify for {quote!r}"


def test_days_off_accepts_positive_working_days_to_one_off() -> None:
    bundle = _make_full_facts(
        {
            "days_off": RawFactExtraction("days_off", "read", 1, "days/week", "6 working days per week", 1),
        }
    )
    res = {f.fact: f for f in verify_dual_readings(bundle, bundle)}
    assert res["days_off"].status == "read"
    assert res["days_off"].value == 1
    assert res["days_off"].unit == "days/week"


def test_daily_hours_refuses_clause_numbers_and_monthly_hours() -> None:
    bad_cases = [
        RawFactExtraction("daily_hours", "read", 8, "hours/day", "Article 8 Hours: 10 hours per day", 1),
        RawFactExtraction("daily_hours", "read", 8, "hours/day", "8 hours per month", 1),
        RawFactExtraction("basic_pay", "read", 2, "SAR/month", "Clause 2: Basic pay 1200 SAR", 1),
        RawFactExtraction("basic_pay", "read", 8, "SAR/month", "المادة ٨: الراتب ١٢٠٠ ريال", 1),
    ]
    for bad_fact in bad_cases:
        bundle = _make_full_facts({bad_fact.fact: bad_fact})
        res = {f.fact: f for f in verify_dual_readings(bundle, bundle)}
        assert res[bad_fact.fact].status == "cannot_verify", f"Expected cannot_verify for {bad_fact}"


def test_arabic_negative_clauses_verify_false_and_ambiguous_refuses() -> None:
    neg_a = _make_full_facts(
        {
            "passport_kept_by_employer": RawFactExtraction(
                "passport_kept_by_employer",
                "read",
                False,
                None,
                "لا يحتفظ صاحب العمل بجواز السفر ويبقى مع العامل.",
                1,
            ),
            "deductions_permitted": RawFactExtraction(
                "deductions_permitted",
                "read",
                False,
                None,
                "لا يجوز خصم أي مبالغ من أجر العامل.",
                1,
            ),
        }
    )
    neg_b = _make_full_facts(
        {
            "passport_kept_by_employer": RawFactExtraction(
                "passport_kept_by_employer",
                "read",
                "employer does not keep passport",
                None,
                "Employer does not keep passport.",
                1,
            ),
            "deductions_permitted": RawFactExtraction(
                "deductions_permitted",
                "read",
                "deductions prohibited",
                None,
                "Deductions are prohibited.",
                1,
            ),
        }
    )
    res = {f.fact: f for f in verify_dual_readings(neg_a, neg_b)}
    assert res["passport_kept_by_employer"].status == "read"
    assert res["passport_kept_by_employer"].value is False
    assert res["deductions_permitted"].status == "read"
    assert res["deductions_permitted"].value is False

    ambiguous = _make_full_facts(
        {
            "passport_kept_by_employer": RawFactExtraction(
                "passport_kept_by_employer",
                "read",
                "employer is not prohibited from keeping passport",
                None,
                "Employer is not prohibited from keeping passport.",
                1,
            )
        }
    )
    amb_res = {f.fact: f for f in verify_dual_readings(ambiguous, ambiguous)}
    assert amb_res["passport_kept_by_employer"].status == "cannot_verify"

    inverted_arabic = _make_full_facts(
        {
            "deductions_permitted": RawFactExtraction(
                "deductions_permitted",
                "read",
                True,
                None,
                "لا يجوز خصم أي مبالغ من أجر العامل.",
                1,
            ),
        }
    )
    inv_res = {f.fact: f for f in verify_dual_readings(inverted_arabic, inverted_arabic)}
    assert inv_res["deductions_permitted"].status == "cannot_verify"


def test_days_off_refuses_missing_weekly_scope_this_month() -> None:
    # Missing weekly scope ("this month") must NOT derive days_off or verify working days/week.
    for unit, val in (("days/week", 1), ("working days/week", 6)):
        bundle = _make_full_facts(
            {
                "days_off": RawFactExtraction("days_off", "read", val, unit, "Working days: 6 this month", 1),
            }
        )
        res = {f.fact: f for f in verify_dual_readings(bundle, bundle)}
        assert res["days_off"].status == "cannot_verify"


def test_weekly_hours_and_working_days_preserved_verbatim() -> None:
    # Explicit weekly hours + working days/week are preserved verbatim (48 != 56, never collapsed to 8 h/day).
    p48_a = _make_full_facts(
        {
            "daily_hours": RawFactExtraction(
                fact="daily_hours",
                status="read",
                value="٤٨",
                unit="hours/week",
                source_text="ساعات العمل الأسبوعية ٤٨ ساعة موزعة على ٦ أيام عمل.",
                page=1,
            ),
            "days_off": RawFactExtraction(
                fact="days_off",
                status="read",
                value="٦",
                unit="working days/week",
                source_text="أيام العمل ٦ أيام في الأسبوع والباقي راحة أسبوعية.",
                page=1,
            ),
        }
    )
    p48_b = _make_full_facts(
        {
            "daily_hours": RawFactExtraction(
                fact="daily_hours",
                status="read",
                value=48,
                unit="hours/week",
                source_text="ساعات العمل الأسبوعية ٤٨ ساعة موزعة على ٦ أيام عمل.",
                page=1,
            ),
            "days_off": RawFactExtraction(
                fact="days_off",
                status="read",
                value=6,
                unit="working days/week",
                source_text="أيام العمل ٦ أيام في الأسبوع والباقي راحة أسبوعية.",
                page=1,
            ),
        }
    )
    c56_a = _make_full_facts(
        {
            "daily_hours": RawFactExtraction(
                fact="daily_hours",
                status="read",
                value=56,
                unit="hours/week",
                source_text="Weekly working hours: 56 hours over 7 working days.",
                page=1,
            ),
            "days_off": RawFactExtraction(
                fact="days_off",
                status="read",
                value=0,
                unit="days/week",
                source_text="7 working days per week",
                page=1,
            ),
        }
    )

    map_48 = {f.fact: f for f in verify_dual_readings(p48_a, p48_b)}
    map_56 = {f.fact: f for f in verify_dual_readings(c56_a, c56_a)}
    assert map_48["daily_hours"].status == "read"
    assert map_48["daily_hours"].value == 48
    assert map_48["daily_hours"].unit == "hours/week"
    assert map_56["daily_hours"].status == "read"
    assert map_56["daily_hours"].value == 56
    assert map_56["daily_hours"].unit == "hours/week"
    assert map_48["daily_hours"].value != map_56["daily_hours"].value
    assert map_48["days_off"].value == 6
    assert map_48["days_off"].unit == "working days/week"
    assert map_56["days_off"].status == "read"
    assert map_56["days_off"].value == 0


def test_disagreement_becomes_cannot_verify() -> None:
    a = _make_full_facts(
        {
            "basic_pay": RawFactExtraction(
                fact="basic_pay",
                status="read",
                value="١٢٠٠",
                unit="ر.س / شهرياً",
                source_text="الراتب الأساسي ١٢٠٠ ريال",
                page=1,
            )
        }
    )
    b = _make_full_facts(
        {
            "basic_pay": RawFactExtraction(
                fact="basic_pay",
                status="read",
                value=1800,
                unit="SAR/month",
                source_text="Basic salary 1800 SAR per month",
                page=1,
            )
        }
    )
    verified = {f.fact: f for f in verify_dual_readings(a, b)}
    pay = verified["basic_pay"]
    assert pay.status == "cannot_verify"
    assert pay.value is None
    assert pay.reading_a == 1200
    assert pay.reading_b == 1800


def test_pipeline_requires_distinct_model_families() -> None:
    adapter1 = CallableAdapter(lambda pages, mode, lang: _make_full_facts(), family="gemini", model_id="g1")
    adapter2 = CallableAdapter(lambda pages, mode, lang: _make_full_facts(), family="gemini", model_id="g2")
    with pytest.raises(ValueError, match="different model families"):
        DocumentReaderPipeline(adapter1, adapter2)


def test_quality_checks_and_pdf_pipeline(tmp_path: Path) -> None:
    low_path = tmp_path / "low.png"
    Image.new("RGB", (640, 480), color=(240, 240, 240)).save(low_path)
    _, low_report = load_document_pages(low_path)
    assert low_report.needs_retake is True
    assert any(issue.code == "low_resolution" for issue in low_report.issues)

    glare_path = tmp_path / "glare.png"
    glare_img = Image.new("RGB", (1280, 960), color=(190, 185, 175))
    draw = ImageDraw.Draw(glare_img)
    draw.ellipse((420, 320, 760, 560), fill=(255, 255, 255))
    glare_img.save(glare_path)
    _, glare_report = load_document_pages(glare_path)
    assert glare_report.needs_retake is True
    assert any(issue.code == "glare_detected" for issue in glare_report.issues)

    pdf_path = tmp_path / "contract.pdf"
    doc = pymupdf.open()
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((72, 72), "Basic salary: 1200 SAR/month")
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((72, 72), "Employer keeps passport: Yes")
    doc.save(pdf_path)
    doc.close()

    def _mock_a(pages, mode, lang):
        assert len(pages) == 2
        assert mode == "direct_original"
        return _make_full_facts(
            {
                "basic_pay": RawFactExtraction(
                    fact="basic_pay",
                    status="read",
                    value="١٢٠٠",
                    unit="ر.س / شهرياً",
                    source_text="الراتب ١٢٠٠ ريال",
                    page=1,
                )
            }
        )

    def _mock_b(pages, mode, lang):
        assert mode == "via_english"
        return _make_full_facts(
            {
                "basic_pay": RawFactExtraction(
                    fact="basic_pay",
                    status="read",
                    value=1200,
                    unit="SAR/month",
                    source_text="الراتب 1200 ريال",
                    page=1,
                )
            }
        )

    pipeline = DocumentReaderPipeline(
        CallableAdapter(_mock_a, family="gemini", model_id="g-test"),
        CallableAdapter(_mock_b, family="claude", model_id="c-test"),
    )
    reading = pipeline.read(pdf_path, language_hint="ar")
    assert reading.page_count == 2
    assert reading.quality.needs_retake is False
    # Aligned with api/formats.py DocumentReading: no local file path in serialized payload.
    assert "document_path" not in reading.to_dict()
    assert set(reading.to_dict().keys()) == {
        "language_hint",
        "page_count",
        "model_a",
        "model_b",
        "quality",
        "facts",
        "notes",
    }
    pay = reading.fact_map()["basic_pay"]
    assert pay.status == "read"
    assert pay.value == 1200
    assert pay.unit == "SAR/month"


def test_parse_model_json_and_anthropic_blocks() -> None:
    raw = """```json
    {"facts": {"daily_hours": {"status": "read", "value": "٨", "unit": "hours/day", "source_text": "ساعات العمل ٨ ساعات", "page": 1}}}
    ```
    Note: Arabic digits converted cleanly."""
    parsed = parse_model_json_response(raw)
    assert parsed["daily_hours"].status == "read"
    assert parsed["daily_hours"].value == "٨"
    assert parsed["basic_pay"].status == "cannot_verify"  # left out of the reply


def test_parse_model_json_skips_prose_braces() -> None:
    trailing_plain = (
        'Note {info}: preamble before JSON.\n'
        '{"facts": {"days_off": {"status": "read", "value": 1, "unit": "days/week", '
        '"source_text": "يوم راحة", "page": 1}}}\n\nAdditional notes: none.'
    )
    parsed_plain = parse_model_json_response(trailing_plain)
    assert parsed_plain["days_off"].value == 1


def test_a_reply_that_names_no_fact_is_an_error_not_not_stated() -> None:
    complete = (
        '{"facts": [{"fact": "basic_pay", "status": "read", "value": 1200, "unit": "SAR/month", '
        '"source_text": "1200", "page": 1}, {"fact": "allowances", "status": "not_stated"}]}'
    )
    assert len(parse_model_json_response(complete)) >= len(FACT_NAMES)
    for reply in (
        "{}",
        '{"facts": []}',
        '{"facts": {}}',
        '{"error": "I cannot read this document"}',
        complete[:-30],  # cut off after the first fact
        '{"facts": {"basic_pay": {"status": "read", "value": 1200}, "allow',
    ):
        with pytest.raises(ValueError):
            parse_model_json_response(reply)


@pytest.mark.parametrize("adapter_class, payload", [
    (AnthropicVisionAdapter, {"stop_reason": "max_tokens", "content": [
        {"type": "text", "text": '{"facts": {"days_off": {"status": "not_stated"}}}'}]}),
    (GeminiVisionAdapter, {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [
        {"text": '{"facts": {"days_off": {"status": "not_stated"}}}'}]}}]}),
])
def test_a_reply_the_provider_marks_as_cut_off_is_an_error(adapter_class, payload, monkeypatch) -> None:
    adapter = adapter_class()
    monkeypatch.setenv(adapter.api_key_env, "test-key-not-real")
    monkeypatch.setattr("urllib.request.urlopen", lambda *_a, **_k: io.BytesIO(json.dumps(payload).encode()))
    with pytest.raises(ValueError, match="cut off"):
        adapter.read_document([], "direct_original")


def test_anthropic_adapter_defaults() -> None:
    adapter = AnthropicVisionAdapter()
    assert adapter.model_id == "claude-sonnet-5-5"
    assert adapter.max_tokens >= 4096

    text = extract_anthropic_text_blocks(
        {
            "content": [
                {"type": "thinking", "thinking": "internal"},
                {"type": "text", "text": '{"facts": {}}'},
            ]
        }
    )
    assert text == '{"facts": {}}'


def test_backend_env_loader_and_gemini_adapter_no_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import io
    import urllib.error
    import urllib.request

    # Refuse frontend-exposed variable prefixes.
    with pytest.raises(ValueError, match="client-exposed"):
        get_backend_api_key("NEXT_PUBLIC_GEMINI_API_KEY")
    with pytest.raises(ValueError, match="client-exposed"):
        get_backend_api_key("VITE_GEMINI_API_KEY")

    # Load from local .env in backend code when not set in process env.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    (tmp_path / ".env").write_text("GEMINI_API_KEY=dummy-test-value\n", encoding="utf-8")
    assert get_backend_api_key("GEMINI_API_KEY", search_dirs=(tmp_path,)) == "dummy-test-value"

    adapter = GeminiVisionAdapter()
    assert adapter.model_id == "gemini-3.8-flash"

    # Verify HTTP 429 is never retried automatically and key goes in header, not URL.
    calls = 0

    def _mock_urlopen(req, timeout=60.0):
        nonlocal calls
        calls += 1
        assert "key=" not in req.full_url
        assert req.headers.get("X-goog-api-key") == "dummy-test-value"
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b"rate limit"))

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-value")
    monkeypatch.setattr(urllib.request, "urlopen", _mock_urlopen)

    page = PageImage(page_number=1, png_bytes=b"png", width=1000, height=1000)
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        adapter.read_document([page], mode="direct_original", language_hint="ar")
    assert exc_info.value.code == 429
    assert calls == 1


def test_gemini_multipart_response_ignores_thought_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    import urllib.request

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-value")
    adapter = GeminiVisionAdapter()
    page = PageImage(page_number=1, png_bytes=b"png", width=1000, height=1000)

    class _FakeResp:
        def __init__(self, payload: dict):
            self._payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self._payload).encode("utf-8")

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=60.0: _FakeResp(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"thought": True, "text": "thinking..."},
                                {
                                    "text": '{"facts": {"basic_pay": {"status": "read", "value": 1200, "unit": "SAR/month", "source_text": "1200 SAR", "page": 1}}}'
                                },
                            ]
                        }
                    }
                ]
            }
        ),
    )
    parsed_gemini = adapter.read_document([page], mode="direct_original", language_hint="ar")
    assert parsed_gemini["basic_pay"].value == 1200

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=60.0: _FakeResp({"candidates": []}))
    with pytest.raises(ValueError, match="no candidates"):
        adapter.read_document([page], mode="direct_original", language_hint="ar")


def test_adaption_default_url_request_shape_and_cli_wiring(monkeypatch: pytest.MonkeyPatch) -> None:
    import base64
    import urllib.request

    assert DEFAULT_ADAPTION_BASE_URL == "https://api.prod.adaptionlabs.ai/api/v1"

    default_adapter = OpenAICompatibleVisionAdapter(model_id="qwen3.5-397b")
    assert default_adapter.base_url == DEFAULT_ADAPTION_BASE_URL
    assert default_adapter.family == "adaption"
    assert default_adapter.api_key_env == "ADAPTION_API_KEY"

    cli_adaption = _build_adapter("adaption:qwen3.5-397b")
    assert isinstance(cli_adaption, OpenAICompatibleVisionAdapter)
    assert cli_adaption.base_url == DEFAULT_ADAPTION_BASE_URL
    assert cli_adaption.family == "adaption"
    assert cli_adaption.api_key_env == "ADAPTION_API_KEY"

    cli_openai = _build_adapter("openai:gpt-4o")
    assert isinstance(cli_openai, OpenAICompatibleVisionAdapter)
    assert cli_openai.base_url == "https://api.openai.com/v1"
    assert cli_openai.family == "openai"
    assert cli_openai.api_key_env == "OPENAI_API_KEY"

    monkeypatch.setenv("ADAPTION_API_KEY", "dummy-adaption-key")
    captured: dict[str, object] = {}

    class _FakeResp:
        def __init__(self, payload: dict):
            self._payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self._payload).encode("utf-8")

    def _mock_urlopen(req, timeout=60.0):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        captured["content_type"] = req.get_header("Content-type")
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp(
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": '{"facts": {"basic_pay": {"status": "read", "value": 1600, "unit": "SAR/month", "source_text": "1600 SAR", "page": 1}}}'
                        },
                    }
                ]
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", _mock_urlopen)

    raw_png = b"\x89PNG-fake-page"
    page = PageImage(page_number=1, png_bytes=raw_png, width=1000, height=1000)
    parsed = cli_adaption.read_document([page], mode="via_english", language_hint="ar")

    assert parsed["basic_pay"].status == "read"
    assert parsed["basic_pay"].value == 1600
    assert captured["url"] == "https://api.prod.adaptionlabs.ai/api/v1/chat/completions"
    assert captured["auth"] == "Bearer dummy-adaption-key"
    assert captured["content_type"] == "application/json"

    body = captured["body"]
    assert isinstance(body, dict)
    assert body["model"] == "qwen3.5-397b"
    assert body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}
    assert "reasoning_effort" not in body
    messages = body["messages"]
    assert len(messages) == 1 and messages[0]["role"] == "user"
    parts = messages[0]["content"]
    assert parts[0]["type"] == "text"
    expected_b64 = base64.b64encode(raw_png).decode("ascii")
    assert parts[1] == {
        "type": "image_url",
        "image_url": {"url": f"data:image/png;base64,{expected_b64}"},
    }

    # Explicit reasoning_effort is forwarded to Adaption payload.
    no_reasoning = _build_adapter("adaption:qwen3.5-397b", reasoning_effort="none")
    assert isinstance(no_reasoning, OpenAICompatibleVisionAdapter)
    assert no_reasoning.reasoning_effort == "none"
    no_reasoning.read_document([page], mode="via_english", language_hint="ar")
    body_with_effort = captured["body"]
    assert isinstance(body_with_effort, dict)
    assert body_with_effort["reasoning_effort"] == "none"


def test_adaption_adapter_error_handling_no_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    import io
    import urllib.error
    import urllib.request

    dummy_key = "dummy-secret-adaption-key"
    monkeypatch.setenv("ADAPTION_API_KEY", dummy_key)
    adapter = OpenAICompatibleVisionAdapter(model_id="qwen3.5-397b")
    page = PageImage(page_number=1, png_bytes=b"png", width=1000, height=1000)

    class _FakeResp:
        def __init__(self, payload: object):
            self._payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self._payload).encode("utf-8")

    # Truncated response (finish_reason == "length") must raise even if JSON looks parseable.
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=60.0: _FakeResp(
            {
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {
                            "content": '{"facts": {"basic_pay": {"status": "read", "value": 1200, "unit": "SAR/month", "source_text": "1200 SAR", "page": 1}}}'
                        },
                    }
                ]
            }
        ),
    )
    with pytest.raises(ValueError, match="cut off.*finish_reason='length'"):
        adapter.read_document([page], mode="via_english", language_hint="ar")

    # Empty, whitespace, None content, missing message, empty choices, and non-dict payload must raise.
    bad_payloads: list[tuple[object, str]] = [
        ([], "not a JSON object"),
        ({"choices": []}, "no choices"),
        ({"choices": [{}]}, "empty"),
        ({"choices": [{"finish_reason": "stop", "message": {"content": ""}}]}, "empty"),
        ({"choices": [{"finish_reason": "stop", "message": {"content": "   "}}]}, "empty"),
        ({"choices": [{"finish_reason": "content_filter", "message": {"content": None}}]}, "content_filter"),
        ({"choices": [{"finish_reason": "stop", "message": {"content": []}}]}, "empty"),
    ]
    for bad_payload, pattern in bad_payloads:
        monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=60.0, p=bad_payload: _FakeResp(p))
        with pytest.raises(ValueError, match=pattern):
            adapter.read_document([page], mode="via_english", language_hint="ar")

    # HTTP 429 must raise a clear RuntimeError, redact any echoed key, and never retry.
    calls = 0

    def _mock_429(req, timeout=60.0):
        nonlocal calls
        calls += 1
        raise urllib.error.HTTPError(
            req.full_url,
            429,
            "Too Many Requests",
            {"Retry-After": "12"},
            io.BytesIO(f"quota exceeded for {dummy_key}".encode("utf-8")),
        )

    monkeypatch.setattr(urllib.request, "urlopen", _mock_429)
    with pytest.raises(RuntimeError) as exc_info:
        adapter.read_document([page], mode="via_english", language_hint="ar")
    message = str(exc_info.value)
    assert "429" in message
    assert "retry_after=12" in message
    assert "qwen3.5-397b" in message
    assert dummy_key not in message
    assert "[redacted]" in message
    assert isinstance(exc_info.value.__cause__, urllib.error.HTTPError)
    assert exc_info.value.__cause__.code == 429
    assert calls == 1


def test_bahraini_dinar_precedence_and_currency_binding() -> None:
    bhd_ok = _make_full_facts(
        {
            "basic_pay": RawFactExtraction(
                fact="basic_pay",
                status="read",
                value=150,
                unit="دينار بحريني/شهر",
                source_text="الراتب الأساسي ١٥٠ دينار بحريني شهرياً.",
                page=1,
            )
        }
    )
    kwd_wrong = _make_full_facts(
        {
            "basic_pay": RawFactExtraction(
                fact="basic_pay",
                status="read",
                value=150,
                unit="KWD/month",
                source_text="الراتب الأساسي ١٥٠ دينار بحريني شهرياً.",
                page=1,
            )
        }
    )
    verified_bhd = {f.fact: f for f in verify_dual_readings(bhd_ok, bhd_ok)}
    verified_kwd = {f.fact: f for f in verify_dual_readings(kwd_wrong, kwd_wrong)}
    assert verified_bhd["basic_pay"].status == "read"
    assert verified_bhd["basic_pay"].unit == "BHD/month"
    assert verified_kwd["basic_pay"].status == "cannot_verify"


def test_contract_arabic_free_housing_and_paid_guard() -> None:
    free_ok = _make_full_facts(
        {
            "allowances": RawFactExtraction(
                fact="allowances",
                status="read",
                value="free housing",
                unit=None,
                source_text="البند الثاني: يوفر صاحب العمل السكن مجاناً دون تكلفة على العامل.",
                page=1,
            )
        }
    )
    paid_bad = _make_full_facts(
        {
            "allowances": RawFactExtraction(
                fact="allowances",
                status="read",
                value="free housing",
                unit=None,
                source_text="السكن غير مجاني وعلى حساب العامل.",
                page=1,
            )
        }
    )
    verified_ok = {f.fact: f for f in verify_dual_readings(free_ok, free_ok)}
    verified_bad = {f.fact: f for f in verify_dual_readings(paid_bad, paid_bad)}
    assert verified_ok["allowances"].status == "read"
    assert verified_ok["allowances"].value == "free housing"
    assert verified_bad["allowances"].status == "cannot_verify"


def test_offline_photo_quality_all_six_retake_reasons_and_no_model_calls(tmp_path: Path) -> None:
    from PIL import ImageFilter

    from reader.preprocess import build_quality_report_from_images

    base = Image.new("RGB", (1200, 1600), color=(238, 238, 234))
    draw = ImageDraw.Draw(base)
    for y in range(140, 1000, 90):
        draw.rectangle((140, y, 1040, y + 40), fill=(25, 25, 25))

    too_small = base.resize((640, 850))
    too_dark = Image.eval(base, lambda v: int(v * 0.28))

    glare = Image.eval(base, lambda v: int(v * 0.85))
    ImageDraw.Draw(glare).ellipse((300, 260, 750, 560), fill=(255, 255, 255))

    blurry = base.filter(ImageFilter.GaussianBlur(radius=3.0))
    cut_off = base.crop((140, 140, 1100, 940)).resize((1200, 1000))

    page_missing = base.copy()
    pm_draw = ImageDraw.Draw(page_missing)
    for y in range(1260, 1520, 60):
        pm_draw.rectangle((140, y, 1040, y + 28), fill=(20, 20, 20))

    expected_cases = [
        ("too_small", too_small, "low_resolution"),
        ("too_dark", too_dark, "unreadable_file"),
        ("glare", glare, "glare_detected"),
        ("blurry", blurry, "unreadable_file"),
        ("cut_off", cut_off, "unreadable_file"),
        ("page_missing", page_missing, "unreadable_file"),
    ]
    for reason, img, expected_code in expected_cases:
        rep = build_quality_report_from_images([img])
        assert rep.needs_retake is True, reason
        matched = [i for i in rep.issues if i.details.get("reason") == reason]
        assert matched, (reason, rep.issues)
        assert matched[0].code == expected_code
        assert "Please retake" in matched[0].message
        assert "because" in matched[0].message

    bad_path = tmp_path / "blurry.png"
    blurry.save(bad_path)

    def _never_call(pages, mode, lang):
        raise AssertionError("Model adapter must not be called when quality check requests retake")

    pipeline = DocumentReaderPipeline(
        CallableAdapter(_never_call, family="gemini", model_id="g"),
        CallableAdapter(_never_call, family="claude", model_id="c"),
    )
    reading = pipeline.read(bad_path, language_hint="ar")
    assert reading.quality.needs_retake is True
    assert any(i.details.get("reason") == "blurry" for i in reading.quality.issues)
    assert all(fact.status == "cannot_verify" for fact in reading.facts)


def test_photo_quality_helium_regression_edge_cases(tmp_path: Path) -> None:
    def _lines(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, *, step: int = 22, color=(30, 30, 30)):
        for y in range(y0, y1, step):
            draw.line([(x0, y), (x1, y)], fill=color, width=3)

    # 1A: Complete 1-page portrait contract with lower signature gap passes.
    im1a = Image.new("RGB", (1200, 1600), (245, 245, 242))
    d = ImageDraw.Draw(im1a)
    _lines(d, 100, 120, 1100, 1100)
    d.rectangle([(120, 1300), (500, 1460)], outline=(30, 30, 30), width=3)
    d.rectangle([(700, 1300), (1080, 1460)], outline=(30, 30, 30), width=3)
    assert check_page_quality(im1a, 1) == []

    # 1B: Vertical 2-page spread passes.
    im1b = Image.new("RGB", (1200, 2200), (65, 58, 52))
    d = ImageDraw.Draw(im1b)
    d.rectangle([(60, 40), (1140, 1060)], fill=(244, 242, 238))
    _lines(d, 120, 100, 1080, 980)
    d.rectangle([(60, 1120), (1140, 2140)], fill=(244, 242, 238))
    _lines(d, 120, 1180, 1080, 2060)
    assert check_page_quality(im1b, 1) == []

    # 1C: 90-degree rotated sideways single page ending abruptly triggers page_missing.
    im1c_base = Image.new("RGB", (1200, 1600), (245, 245, 242))
    _lines(ImageDraw.Draw(im1c_base), 100, 100, 1100, 1520)
    im1c = im1c_base.rotate(90, expand=True)
    iss_1c = check_page_quality(im1c, 1)
    assert any(i.details.get("reason") == "page_missing" for i in iss_1c), iss_1c

    # 2A: Clean white card on dark desk is not false-flagged as glare.
    im2a = Image.new("RGB", (1400, 1000), (35, 32, 30))
    d = ImageDraw.Draw(im2a)
    d.rectangle([(250, 150), (1150, 850)], fill=(248, 248, 246))
    _lines(d, 300, 210, 1100, 760)
    assert check_page_quality(im2a, 1) == []

    # 2B: Flash glare ellipse on ambient bright paper triggers glare.
    im2b = Image.new("RGB", (1200, 1600), (235, 234, 230))
    d = ImageDraw.Draw(im2b)
    _lines(d, 100, 100, 1100, 1100)
    d.rectangle([(120, 1300), (500, 1460)], outline=(30, 30, 30), width=3)
    d.ellipse([(320, 500), (880, 950)], fill=(255, 255, 255))
    iss_2b = check_page_quality(im2b, 1)
    assert [i.details.get("reason") for i in iss_2b] == ["glare"]

    # 3: Blurry photo framed inside sharp dark viewer triggers blurry.
    im3 = Image.new("RGB", (1200, 1800), (18, 20, 24))
    d = ImageDraw.Draw(im3)
    d.rectangle([(60, 120), (1140, 1680)], fill=(240, 238, 234))
    _lines(d, 120, 200, 1080, 1520)
    inner = im3.crop((60, 120, 1140, 1680)).filter(ImageFilter.GaussianBlur(radius=4.5))
    im3.paste(inner, (60, 120))
    d.rectangle([(0, 0), (1200, 80)], fill=(28, 30, 36))
    d.line([(40, 40), (120, 40)], fill=(240, 240, 240), width=4)
    iss_3 = check_page_quality(im3, 1)
    assert any(i.details.get("reason") == "blurry" for i in iss_3), iss_3

    # 4: Crisp dark-mode WhatsApp screenshot passes.
    im4 = Image.new("RGB", (1080, 1920), (17, 27, 33))
    d = ImageDraw.Draw(im4)
    d.rounded_rectangle([(80, 220), (960, 1600)], radius=24, fill=(32, 44, 51))
    _lines(d, 120, 280, 900, 1520, step=34, color=(245, 245, 245))
    assert check_page_quality(im4, 1) == []

    # 5A: Cropped contract inside dark 24px frame triggers cut_off.
    im5a = Image.new("RGB", (1200, 1600), (24, 24, 28))
    d = ImageDraw.Draw(im5a)
    d.rectangle([(24, 24), (1176, 1576)], fill=(244, 242, 238))
    _lines(d, 24, 100, 1176, 1480)
    iss_5a = check_page_quality(im5a, 1)
    assert any(i.details.get("reason") == "cut_off" for i in iss_5a), iss_5a

    # 5B: Clean solid navy top header banner passes.
    im5b = Image.new("RGB", (1200, 1600), (245, 245, 242))
    d = ImageDraw.Draw(im5b)
    d.rectangle([(0, 0), (1200, 140)], fill=(18, 42, 84))
    _lines(d, 100, 220, 1100, 1300)
    d.rectangle([(120, 1380), (480, 1500)], outline=(30, 30, 30), width=3)
    assert check_page_quality(im5b, 1) == []

    # Single-page PDF completeness via text cue vs signature.
    sig_pdf = tmp_path / "sig_contract.pdf"
    doc_ok = pymupdf.open()
    page = doc_ok.new_page(width=595, height=842)
    page.insert_text((72, 96), "Employment Contract\nSalary: 2500 SAR\nSigned by Employee and Employer")
    doc_ok.save(sig_pdf)
    doc_ok.close()
    _, rep_pdf_ok = load_document_pages(sig_pdf, check_completeness=True)
    assert rep_pdf_ok.needs_retake is False, rep_pdf_ok.issues

    cont_pdf = tmp_path / "page1_only.pdf"
    doc_cont = pymupdf.open()
    page2 = doc_cont.new_page(width=595, height=842)
    page2.insert_text((72, 96), "Employment Contract\nClause 1: Salary\nPage 1 of 2")
    doc_cont.save(cont_pdf)
    doc_cont.close()
    _, rep_pdf_cont = load_document_pages(cont_pdf, check_completeness=True)
    assert rep_pdf_cont.needs_retake is True
    assert any(i.details.get("reason") == "page_missing" for i in rep_pdf_cont.issues)

    # Helium round-2 fixes: fractions/dates in signed 1-page PDFs, scanned image-only PDFs, and >28% glare.
    frac_pdf = tmp_path / "frac_signed.pdf"
    doc_frac = pymupdf.open()
    page_frac = doc_frac.new_page(width=595, height=842)
    page_frac.insert_text(
        (72, 96),
        "Employment Contract\nStart date: 1/2/2026\nWeekly rest: 1/2 day off\nRatio 1/3 deducted\nSignature: _____",
    )
    doc_frac.save(frac_pdf)
    doc_frac.close()
    _, rep_frac = load_document_pages(frac_pdf, check_completeness=True)
    assert rep_frac.needs_retake is False, rep_frac.issues
    assert any(i.details.get("reason") == "page_missing" for i in check_page_quality(im1a, 1, pdf_page_text="Page 1/2"))
    assert any(i.details.get("reason") == "page_missing" for i in check_page_quality(im1a, 1, pdf_page_text="Terms\n1/2\nSigned"))

    # Scanned image-only 1-page PDF (empty text layer) falls back to visual page_missing detection.
    scan_dense = Image.new("RGB", (1200, 1600), (245, 245, 242))
    _lines(ImageDraw.Draw(scan_dense), 100, 100, 1100, 1520)
    scan_img_path = tmp_path / "scan_page1.png"
    scan_dense.save(scan_img_path)
    scan_pdf = tmp_path / "scanned_page1_only.pdf"
    doc_scan = pymupdf.open()
    page_scan = doc_scan.new_page(width=595, height=794)
    page_scan.insert_image(page_scan.rect, filename=str(scan_img_path))
    doc_scan.save(scan_pdf)
    doc_scan.close()
    _, rep_scan = load_document_pages(scan_pdf, check_completeness=True)
    assert rep_scan.needs_retake is True
    assert any(i.details.get("reason") == "page_missing" for i in rep_scan.issues)

    # Large (>28%) flash glare blowout on shaded ambient paper (~216 luma) triggers glare.
    big_glare = Image.new("RGB", (1200, 1600), (216, 216, 216))
    d_bg = ImageDraw.Draw(big_glare)
    _lines(d_bg, 100, 120, 1100, 1100)
    d_bg.rectangle([(120, 1300), (500, 1460)], outline=(30, 30, 30), width=3)
    d_bg.ellipse([(96, 288), (1104, 1152)], fill=(255, 255, 255))
    iss_bg = check_page_quality(big_glare, 1)
    assert any(i.details.get("reason") == "glare" for i in iss_bg), iss_bg


def test_hard_cases_h08_h17_to_h20_not_cut_off_and_light_desk_crop_caught() -> None:
    hard_cases = Path(__file__).resolve().parents[2] / "testset" / "hard" / "cases"
    for case_id in ("H08", "H17", "H18", "H19", "H20"):
        pages = sorted((hard_cases / case_id).glob("page_*.png"))
        assert pages, case_id
        for idx, page_path in enumerate(pages, start=1):
            with Image.open(page_path) as img:
                issues = check_page_quality(img, idx, total_pages=len(pages), check_completeness=True)
            reasons = [issue.details.get("reason") for issue in issues]
            assert "cut_off" not in reasons, (case_id, page_path.name, issues)
            if case_id == "H18" and idx == 3:
                assert reasons == ["glare"], (case_id, page_path.name, issues)
            else:
                assert issues == [], (case_id, page_path.name, issues)

    # Cropped white page sitting on a uniform light desk (~180 luma) must still trigger cut_off.
    light_desk = Image.new("RGB", (1200, 1600), (180, 180, 180))
    draw = ImageDraw.Draw(light_desk)
    draw.rectangle([(40, 40), (1160, 1560)], fill=(242, 240, 236))
    for y in range(100, 1500, 25):
        draw.line([(40, y), (1160, y)], fill=(30, 30, 30), width=4)
    iss_ld = check_page_quality(light_desk, 1)
    assert any(issue.details.get("reason") == "cut_off" for issue in iss_ld), iss_ld
