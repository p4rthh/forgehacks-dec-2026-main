"""Reader checks found on multi-page filled forms (hard set). Offline, no model calls."""

from __future__ import annotations

import json

import pytest

from reader.adapters import GeminiVisionAdapter, parse_model_json_response
from reader.schema import FACT_NAMES, RawFactExtraction
from reader.verifier import verify_dual_readings


def _reading(name: str | None = None, **fields) -> dict[str, RawFactExtraction]:
    facts = {n: RawFactExtraction(fact=n, status="not_stated") for n in FACT_NAMES}
    if name:
        facts[name] = RawFactExtraction(fact=name, status="read", **fields)
    return facts


def _verify_same(name: str, **fields):
    facts = verify_dual_readings(_reading(name, **fields), _reading(name, **fields))
    return {f.fact: f for f in facts}[name]


@pytest.mark.parametrize(
    "name,value,unit,quote",
    [
        ("basic_pay", 1500, "AED/month", "براتب شهري أساسي قدره ( ١٥٠٠ ) درهم"),
        ("basic_pay", 2100, "SAR/month", "أجرًا أساسيًا قدره (2100) فقط .................... ريال سعودي"),
        ("daily_hours", 48, "hours/week", "(٤٨ ساعة أسبوعيًا)"),
        ("days_off", 1, "days/week", "يوم راحة أسبوعية مدفوعة الأجر كل أسبوع"),
        ("days_off", 1, "working days/week", "لا يزيد عدد أيام العمل عن (1) أيام في الأسبوع"),
        ("contract_length_months", 24, "months", "مدة هذا العقد هي سنتان"),
        ("contract_length_months", 36, "months", "مدة هذا العقد ( ٣ سنوات )"),
        ("probation_days", 180, "days", "لفترة اختبار مدتها ستة أشهر قابلة للتمديد لمدة ثلاثة أشهر"),
        ("probation_days", 90, "days", "وتعتبر الأشهر الثلاثة الأولى فترة تجربة"),
        ("contract_length_months", 24, "months", "مدة هذا العقد سنتان تبدأ من 01/01/2024 إلى 31/12/2025"),
        ("contract_length_months", 24, "months", "بعد 90 يوماً تكون مدة العقد سنتان"),
        ("days_off", 2, "days/week", "يومان راحة أسبوعية"),
        ("days_off", 1, "days/week", "أحقية الطرف الثاني في الحصول على يوم راحة أسبوعية مدفوع الأجر"),
        ("days_off", 1, "days/week", "يوم راحة أسبوعياً"),
        ("contract_length_months", 48, "months", "مدة هذا العقد أربع سنوات"),
        ("probation_days", 120, "days", "فترة تجربة أربعة أشهر"),
        ("contract_length_months", 24, "months", "2-year contract"),
        ("probation_days", 180, "days", "6-month probation"),
        ("daily_hours", 10, "hours/day", "10 hours shift per day including 1 hour break"),
        ("deductions_permitted", True, None, "يجوز الخصم من الأجر إذا وافق العامل سلفاً"),
    ],
)
def test_form_line_quote_is_accepted(name, value, unit, quote) -> None:
    fact = _verify_same(name, value=value, unit=unit, source_text=quote)
    assert (fact.status, fact.value) == ("read", value)


@pytest.mark.parametrize(
    "name,value,unit,quote",
    [
        # A blank printed line holds no number, so a number from memory is refused.
        ("probation_days", 90, "days", "لفترة تجربة مدتها (........) يوماً"),
        ("contract_length_months", 24, "months", "مدة هذا العقد (سنوات) تبدأ من تاريخ"),
        # Units must agree: two years is not two months, six months is not six days.
        ("contract_length_months", 2, "months", "مدة هذا العقد 2 سنوات"),
        ("probation_days", 6, "days", "لفترة اختبار مدتها 6 أشهر"),
        # The extension is not the base period.
        ("probation_days", 90, "days", "مدتها ستة أشهر قابلة للتمديد لمدة ثلاثة أشهر"),
        ("basic_pay", 1500, "AED/month", "1500 فقط ريال سعودي"),
        ("basic_pay", 5, "SAR/month", "5 (....) فقط 1800 ريال سعودي"),
        ("daily_hours", 8, "hours/day", "راحة لا تقل عن 8 ساعات يومياً"),
        ("recruitment_fees_paid_by", "employer", None, "تتحمل جهة العمل رسوم الاقامة للموظف"),
        ("deductions_permitted", True, None, "يخصم القرض من مستحقات الطرف الثاني على أقساط شهرية"),
        # Compound numbers, halves and ranges are not one exact number.
        ("probation_days", 10, "days", "فترة تجربة خمسة عشر يوما"),
        ("contract_length_months", 4, "months", "twenty four months"),
        ("contract_length_months", 24, "months", "مدة هذا العقد سنتان ونصف"),
        ("contract_length_months", 24, "months", "contract length 1-2 years"),
        ("probation_days", 180, "days", "probation 3 to 6 months"),
        ("recruitment_fees_paid_by", "employer", None, "تتحمل جهة العمل رسوم الإقامة الصادرة من مكتب العمل"),
        ("daily_hours", 24, "hours/week", "راحة لا تقل عن 24 ساعة أسبوعياً"),
        ("days_off", 1, "days/week", "لا يوجد يوم راحة أسبوعية"),
        ("days_off", 1, "days/week", "بدون يوم راحة أسبوعية"),
        # A zero misread as punctuation must not become "one day".
        ("days_off", 1, "days/week", "البند الخامس: الراحة الأسبوعية ، يوم إجازة أسبوعياً."),
        ("days_off", 1, "days/week", "البند الخامس: الراحة الأسبوعية · يوم إجازة أسبوعياً."),
        ("daily_hours", 24, "hours/week", "يمنح صاحب العمل راحة لا تقل عن 24 ساعة أسبوعياً"),
        ("daily_hours", 8, "hours/day", "تلتزم جهة العمل بمنح راحة لا تقل عن 8 ساعات يومياً"),
        ("probation_days", 30, "days", "فترة تجربة خمسة وثلاثين يوماً"),
        ("contract_length_months", 30, "months", "مدة العقد ستة وثلاثين شهراً"),
        ("probation_days", 180, "days", "probation three or six months"),
        ("probation_days", 180, "days", "فترة تجربة ثلاثة أو ستة أشهر"),
        ("contract_length_months", 24, "months", "مدة هذا العقد سنة أو سنتين"),
        ("probation_days", 180, "days", "probation 3/6 months"),
        ("contract_length_months", 12, "months", "contract length 1 year and 6 months"),
        ("contract_length_months", 6, "months", "مدة العقد سنة وستة أشهر"),
        ("contract_length_months", 36, "months", "3 saal 6 mahine"),
        ("contract_length_months", 24, "months", "مدة هذا العقد سنتان وشهران تبدأ من تاريخ مباشرة العمل"),
        ("contract_length_months", 3, "months", "تكون فترة التجربة ثلاثة أشهر ومدة هذا العقد سنتان"),
        ("probation_days", 60, "days", "مدة العقد شهرين وفترة التجربة 30 يوماً"),
        ("deductions_permitted", True, None, "Employer may deduct for loans from salary"),
        ("deductions_permitted", True, None, "يجوز الخصم من الأجر لسداد أي دين وسلفة"),
    ],
)
def test_unsupported_value_is_refused(name, value, unit, quote) -> None:
    assert _verify_same(name, value=value, unit=unit, source_text=quote).status == "cannot_verify"


def test_contract_silence_on_a_form_line_is_not_a_missing_term() -> None:
    facts = {f.fact: f for f in verify_dual_readings(_reading(), _reading())}
    for name in ("basic_pay", "job_title", "contract_length_months", "total_pay"):
        assert facts[name].status == "cannot_verify", name
    assert facts["days_off"].status == "not_stated"
    promise = {f.fact: f for f in verify_dual_readings(_reading(), _reading(), promise_mode=True)}
    assert all(f.status == "not_stated" for f in promise.values())


def test_stated_total_stands_without_a_basic_line() -> None:
    fields = {"value": 2000, "unit": "SAR/month", "source_text": "2000 ريال سعودي"}
    facts = {f.fact: f for f in verify_dual_readings(_reading("total_pay", **fields), _reading("total_pay", **fields))}
    assert facts["total_pay"].status == "read"
    assert facts["basic_pay"].status == "not_stated"


def test_conditional_flag_disagreement_is_not_agreement() -> None:
    quote = "No deductions except for damage"
    a = _reading("deductions_permitted", value=True, source_text=quote, conditional_only=True)
    b = _reading("deductions_permitted", value=False, source_text=quote, conditional_only=True)
    facts = {f.fact: f for f in verify_dual_readings(a, b)}
    assert facts["deductions_permitted"].status == "cannot_verify"


@pytest.mark.parametrize("yes,no", [("true", "false"), ("yes", "no"), ("deductions permitted", "deductions prohibited")])
def test_conditional_flag_disagreement_in_words(yes, no) -> None:
    quote = "No deductions except for damage"
    a = _reading("deductions_permitted", value=yes, source_text=quote, conditional_only=True)
    b = _reading("deductions_permitted", value=no, source_text=quote, conditional_only=True)
    facts = {f.fact: f for f in verify_dual_readings(a, b)}
    assert facts["deductions_permitted"].status == "cannot_verify"


@pytest.mark.parametrize("quote", ["approx 2 years contract", "contract about 2 years", "2 साल लगभग"])
def test_approximate_promise_duration_is_not_made_exact(quote) -> None:
    fields = {"value": 24, "unit": "months", "source_text": quote}
    facts = verify_dual_readings(
        _reading("contract_length_months", **fields), _reading("contract_length_months", **fields), promise_mode=True
    )
    assert {f.fact: f for f in facts}["contract_length_months"].status == "cannot_verify"


@pytest.mark.parametrize("quote", ["مدة العقد تقريب\u064bا سنتان", "مدة العقد سنتان تقريباً"])
def test_approximate_arabic_promise_duration(quote) -> None:
    fields = {"value": 24, "unit": "months", "source_text": quote}
    facts = verify_dual_readings(
        _reading("contract_length_months", **fields), _reading("contract_length_months", **fields), promise_mode=True
    )
    assert {f.fact: f for f in facts}["contract_length_months"].status == "cannot_verify"


def test_rest_day_written_in_words_is_read_from_a_promise_too() -> None:
    fields = {"value": 1, "unit": "days/week", "source_text": "يوم راحة أسبوعية"}
    facts = verify_dual_readings(_reading("days_off", **fields), _reading("days_off", **fields), promise_mode=True)
    assert {f.fact: f for f in facts}["days_off"].status == "read"


@pytest.mark.parametrize(
    "quote,expected",
    [
        ("يخصم من مستحقات الطرف الثاني على اقساط شهرية بواقع 10%", "cannot_verify"),
        ("deducted from salary in monthly instalments", "cannot_verify"),
        ("لا تجوز الاستقطاعات العامة إلا لسداد سلفة موثقة فقط", "read"),
        ("Deductions only for documented advance repayment", "read"),
    ],
)
def test_conditional_deductions_need_restricting_words(quote, expected) -> None:
    fields = {"value": True, "source_text": quote, "conditional_only": True}
    facts = verify_dual_readings(_reading("deductions_permitted", **fields), _reading("deductions_permitted", **fields))
    assert {f.fact: f for f in facts}["deductions_permitted"].status == expected


@pytest.mark.parametrize("flag", ["from_header", "conditional_only"])
@pytest.mark.parametrize("raw,expected", [(True, True), ("true", True), (False, False), ("False", False), (None, False)])
def test_boolean_flags_are_parsed_strictly(flag, raw, expected) -> None:
    payload = {"facts": {"deductions_permitted": {"status": "read", "value": True, flag: raw}}}
    fact = parse_model_json_response(json.dumps(payload))["deductions_permitted"]
    assert (fact.status, getattr(fact, flag)) == ("read", expected)


@pytest.mark.parametrize("flag", ["from_header", "conditional_only"])
@pytest.mark.parametrize("raw", ["no", 1, 0, [], {}])
def test_unreadable_boolean_flag_is_not_trusted(flag, raw) -> None:
    payload = {"facts": {"deductions_permitted": {"status": "read", "value": True, flag: raw}}}
    fact = parse_model_json_response(json.dumps(payload))["deductions_permitted"]
    assert fact.status == "cannot_verify"


@pytest.mark.parametrize("level", [None, "low"])
def test_gemini_thinking_level_is_sent_only_when_set(monkeypatch, level) -> None:
    sent: list[dict] = []

    class _Reply:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            text = json.dumps({"facts": {"job_title": {"status": "not_stated"}}})
            return json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()

    def _urlopen(request, timeout):
        sent.append(json.loads(request.data))
        return _Reply()

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-test")
    monkeypatch.setattr("urllib.request.urlopen", _urlopen)
    GeminiVisionAdapter(model_id="gemini-test", thinking_level=level).read_document([], "direct_original")
    expected = None if level is None else {"thinkingLevel": level}
    assert sent[0]["generationConfig"].get("thinkingConfig") == expected


# Cases from the fourth cross-model review. Each one showed a wrong value as certain.
@pytest.mark.parametrize(
    "name,value,unit,quote",
    [
        # "a day" (accusative singular) is not the dual "two days".
        ("days_off", 2, "days/week", "يمنح العامل يوم\u064bا راحة أسبوعية"),
        # A compound number behind the definite article.
        ("probation_days", 5, "days", "وتعتبر الأيام الخمسة عشر الأولى فترة تجربة"),
        ("probation_days", 5, "days", "وتعتبر الأيام الخمسة والثلاثين الأولى فترة تجربة"),
        ("contract_length_months", 48, "months", "مدة العقد هي السنوات الأربع عشرة الأولى"),
        # Two different durations side by side are a range or a sum.
        ("probation_days", 90, "days", "probation 3 months - 6 months"),
        ("probation_days", 90, "days", "probation 3 months / 6 months"),
        ("probation_days", 90, "days", "3 महीने से 6 महीने"),
        ("contract_length_months", 12, "months", "contract 1 year - 2 years"),
        ("contract_length_months", 12, "months", "contract 1 year / 2 years"),
        ("contract_length_months", 12, "months", "مدة العقد سنة واحدة إلى سنتين"),
        ("contract_length_months", 36, "months", "3-year-6-month contract"),
        ("probation_days", 30, "days", "probation 1 month, 15 days"),
        ("probation_days", 180, "days", "probation 6 months 15 days"),
        ("probation_days", 30, "days", "probation 1 month 2 weeks"),
        # An extension named first is not the base period.
        ("probation_days", 60, "days", "يجوز تمديد فترة الاختبار لمدة شهرين عن المدة الأصلية البالغة ثلاثة أشهر"),
        # A saved reading: the base period is misread, so only the extension has an amount.
        ("probation_days", 90, "days", "لفترة اختبار مدتها سنة أشهر قابلة للتمديد لمدة ثلاثة أشهر"),
        # Hundreds.
        ("probation_days", 30, "days", "probation one hundred and thirty days"),
        ("probation_days", 90, "days", "probation one hundred and ninety days"),
        ("probation_days", 30, "days", "فترة تجربة مائة و ثلاثين يوم\u064bا"),
        # A clause number is not part of the duration.
        ("contract_length_months", 24, "months", "البند 2 - سنة واحدة"),
        ("contract_length_months", 24, "months", "Section 2 - Year of joining: 2024"),
        # The only number in the quote is not the pay.
        ("basic_pay", 5, "SAR/month", "5 (....) فقط ريال سعودي"),
        ("basic_pay", 2, "AED/month", "2-year contract paid in AED"),
        ("basic_pay", 10, "AED/month", "10% deduction from salary in AED"),
        ("basic_pay", 90, "SAR/month", "فترة تجربة 90 يوم\u064bا وراتب بالريال السعودي"),
        # A negated rest day.
        ("days_off", 1, "days/week", "Weekly schedule: worker doesn't get one day off."),
        ("days_off", 1, "days/week", "Weekly: employee never gets one day off."),
        ("days_off", 2, "days/week", "عدم منح يومين راحة أسبوعية"),
        ("days_off", 2, "days/week", "غير مستحق يومين راحة أسبوعية"),
        # Probation read from the contract term.
        ("probation_days", 720, "days", "agreement term is 24 months and probation is 3 months"),
        ("probation_days", 720, "days", "العقد لمدة 24 شهرا والتجربة 90 يوما"),
        # The unit sent with the number has to be the one the fact is stored in.
        ("contract_length_months", 24, "years", "2-year contract"),
        ("contract_length_months", 24, "months", "مدة العقد سنتان تقريب\u064bا"),
        ("daily_hours", 8, "hours/day", "At least 8 hours rest per day from work"),
        ("daily_hours", 8, "hours/day", "راحة لا تقل عن 8 ساعات يومياً من العمل"),
    ],
)
def test_review_wrong_value_is_refused(name, value, unit, quote) -> None:
    assert _verify_same(name, value=value, unit=unit, source_text=quote).status == "cannot_verify"


@pytest.mark.parametrize(
    "value,quote",
    [
        (True, "يجوز الخصم من الأجر ولا يحق للعامل الاعتراض"),
        (True, "Employer may make any deductions as needed, not just for loans."),
        (True, "Employer may make deductions not only for loans."),
        (False, "No deductions are permitted."),
        (True, "لا يجوز تشغيل الطرف الثاني أكثر من ١٢ ساعة يوميا"),
    ],
)
def test_conditional_needs_an_exception_to_a_deduction(value, quote) -> None:
    fact = _verify_same("deductions_permitted", value=value, source_text=quote, conditional_only=True)
    assert fact.status == "cannot_verify"


# Cases from the same review where a true clause was dropped, so no warning was raised.
@pytest.mark.parametrize(
    "name,value,quote",
    [
        ("recruitment_fees_paid_by", "worker", "Worker shall pay visa fee and air ticket."),
        ("recruitment_fees_paid_by", "worker", "يتحمل العامل رسوم التأشيرة وتكاليف السفر"),
        ("deductions_permitted", True, "Employer may deduct from salary for loans, fines, or any other losses."),
        ("deductions_permitted", True, "يجوز الخصم من الأجر لسداد القرض أو أي خسارة أو مخالفة أخرى"),
    ],
)
def test_review_true_clause_is_kept(name, value, quote) -> None:
    fact = _verify_same(name, value=value, source_text=quote)
    assert (fact.status, fact.value) == ("read", value)


@pytest.mark.parametrize(
    "name,value,quote",
    [
        # Seen in a saved reading: the employer pays, the model answered "worker".
        ("recruitment_fees_paid_by", "worker", "تتحمل جهة العمل تكاليف ورسوم التأشيرة الموظف."),
        ("recruitment_fees_paid_by", "worker", "لا يتحمل العامل رسوم التأشيرة"),
        ("recruitment_fees_paid_by", "worker", "Worker pays the exit visa fee."),
        ("recruitment_fees_paid_by", "employer", "Company pays visa fee"),
        ("deductions_permitted", True, "Deductions only for loans, no other deductions"),
    ],
)
def test_review_widening_stays_narrow(name, value, quote) -> None:
    assert _verify_same(name, value=value, source_text=quote).status == "cannot_verify"


@pytest.mark.parametrize(
    "name,value,unit,quote",
    [
        # A notice period after the probation period is not a second probation period.
        ("probation_days", 90, "days", "وتعتبر الأشهر الثلاثة الأولى فترة تجريبية، ويحق إنهاء العقد بإشعار قبل ثلاثة أيام على الأقل."),
        ("probation_days", 180, "days", "probation 6 months (180 days)"),
        ("basic_pay", 1500, "SAR/month", "يدفع الطرف الأول للطرف الثاني أجر\u064bا أساسي\u064bا 1500 (.............) فقط ............. ريال سعودي"),
    ],
)
def test_review_fixes_keep_real_form_lines(name, value, unit, quote) -> None:
    fact = _verify_same(name, value=value, unit=unit, source_text=quote)
    assert (fact.status, fact.value) == ("read", value)


def test_fact_left_out_of_a_reply_is_not_read_as_not_stated() -> None:
    reply = parse_model_json_response(json.dumps({"facts": {"daily_hours": {"status": "not_stated"}}}))
    facts = {f.fact: f for f in verify_dual_readings(reply, reply)}
    assert facts["daily_hours"].status == "not_stated"
    assert facts["days_off"].status == "cannot_verify"


# Cases from the fifth review, on the fixes above.
@pytest.mark.parametrize(
    "name,value,quote",
    [
        ("recruitment_fees_paid_by", "worker", "The worker pays for meals, while the employer pays the visa fee."),
        ("recruitment_fees_paid_by", "worker", "Worker pays personal expenses; employer pays visa fee."),
        ("recruitment_fees_paid_by", "worker", "يتحمل العامل تكاليف السكن والطعام وتتحمل جهة العمل رسوم التأشيرة"),
        ("recruitment_fees_paid_by", "worker", "Worker pays nothing for the visa."),
        ("recruitment_fees_paid_by", "worker", "Worker pays none of the visa fee."),
        ("recruitment_fees_paid_by", "worker", "Worker pays the visa renewal fee."),
        ("deductions_permitted", True, "Employer may deduct from salary for repayment of loans and other advances."),
        ("deductions_permitted", True, "يجوز الخصم من الأجر أو أي مستحقات أخرى لسداد القرض"),
    ],
)
def test_second_review_wrong_value_is_refused(name, value, quote) -> None:
    assert _verify_same(name, value=value, source_text=quote).status == "cannot_verify"


@pytest.mark.parametrize(
    "quote",
    ["Employer may deduct for loans; no other deductions are permitted.", "يجوز الخصم من الأجر لسداد القرض ولا يجوز أي خصم آخر"],
)
def test_ruling_out_other_deductions_is_refused(quote) -> None:
    fact = _verify_same("deductions_permitted", value=True, source_text=quote, conditional_only=True)
    assert fact.status == "cannot_verify"


@pytest.mark.parametrize(
    "name,value,unit,quote",
    [
        ("probation_days", 90, "days", "Under this agreement, the probation period is 3 months (90 days)."),
        ("basic_pay", 1500, "SAR/month", "يدفع الطرف الأول للطرف الثاني أجر\u064bا أساسي\u064bا 1500 فقط ألف وخمسمائة ريال سعودي"),
        ("basic_pay", 1500, "SAR/month", "يدفع الطرف الأول للطرف الثاني أجر\u064bا أساسي\u064bا 1500 (ألف وخمسمائة) فقط ريال سعودي"),
    ],
)
def test_second_review_true_clause_is_kept(name, value, unit, quote) -> None:
    fact = _verify_same(name, value=value, unit=unit, source_text=quote)
    assert (fact.status, fact.value) == ("read", value)


# Cases from the sixth review.
@pytest.mark.parametrize(
    "name,value,unit,quote",
    [
        ("probation_days", 60, "days", "يجوز تمديد فترة الاختبار لمدة شهرين"),
        ("probation_days", 60, "days", "Probation may be extended by 60 days."),
        ("contract_length_months", 12, "months", "The contract may be extended for 1 year."),
        ("contract_length_months", 12, "months", "مدة العقد قابلة للتمديد لمدة سنة"),
        ("probation_days", 90, "days", "This agreement is for 3 months, with a probation period of 30 days."),
        ("probation_days", 365, "days", "The term of this agreement is 12 months, with a probation period of 90 days."),
    ],
)
def test_third_review_wrong_duration_is_refused(name, value, unit, quote) -> None:
    assert _verify_same(name, value=value, unit=unit, source_text=quote).status == "cannot_verify"


@pytest.mark.parametrize(
    "quote",
    [
        "يجوز الخصم من الأجر لسداد القرض ويجوز أي خصم آخر",
        "يجوز الخصم من الأجر وأي خصومات أخرى",
        "يجوز استقطاع أقساط القرض أو استقطاعات أخرى",
    ],
)
def test_permitting_other_deductions_is_not_conditional(quote) -> None:
    fact = _verify_same("deductions_permitted", value=True, source_text=quote, conditional_only=True)
    assert fact.status == "cannot_verify"


@pytest.mark.parametrize(
    "name,value,quote",
    [
        ("deductions_permitted", True, "Employer may deduct from salary for loans and other deductions."),
        ("deductions_permitted", True, "Employer may deduct from salary for loans and other charges."),
        ("deductions_permitted", True, "يجوز الخصم من الأجر لسداد القرض أو أي التزامات أخرى"),
        ("deductions_permitted", True, "يجوز الخصم من الأجر لسداد القرض أو أي خصومات أخرى"),
        ("recruitment_fees_paid_by", "worker", "The worker pays for the visa."),
        ("recruitment_fees_paid_by", "worker", "The worker shall bear the cost of the visa."),
        ("recruitment_fees_paid_by", "worker", "The worker pays the work visa fee."),
        ("recruitment_fees_paid_by", "worker", "The worker pays for placement."),
        ("recruitment_fees_paid_by", "worker", "يتحمل العامل تكلفة التأشيرة"),
        ("recruitment_fees_paid_by", "worker", "يتحمل العامل رسوم إصدار التأشيرة"),
        ("recruitment_fees_paid_by", "worker", "يدفع العامل ثمن التأشيرة"),
        ("recruitment_fees_paid_by", "worker", "يتحمل العامل رسوم السفر والتأشيرة"),
    ],
)
def test_third_review_warning_clause_is_kept(name, value, quote) -> None:
    fact = _verify_same(name, value=value, source_text=quote)
    assert (fact.status, fact.value) == ("read", value)


@pytest.mark.parametrize(
    "quote",
    ["Worker pays for the visa renewal.", "Worker pays the visa-renewal fee.", "يتحمل العامل رسوم إصدار تأشيرة الخروج"],
)
def test_visa_charges_after_arrival_are_not_recruitment(quote) -> None:
    assert _verify_same("recruitment_fees_paid_by", value="worker", source_text=quote).status == "cannot_verify"


# Cases from the seventh review. Each is fixed by refusing more.
@pytest.mark.parametrize(
    "name,value,unit,quote",
    [
        ("probation_days", 60, "days", "لا يجوز تمديد فترة التجربة إلا لمدة 60 يوم\u064bا بعد مدتها الأصلية البالغة 90 يوم\u064bا"),
        ("contract_length_months", 6, "months", "لا يجوز تمديد مدة العقد لأكثر من 6 أشهر بعد مدته الأساسية البالغة 12 شهر\u064bا"),
        ("contract_length_months", 6, "months", "مدة العقد ؟ أشهر. لا يجوز تمديده لأكثر من 6 أشهر"),
        ("probation_days", 60, "days", "The probation period shall not be extended for more than 60 days beyond the initial 90 days."),
        ("contract_length_months", 6, "months", "The initial term shall not be extended by more than 6 months beyond the original 12 months."),
        ("probation_days", 60, "days", "shall not be extended by more than 60 days"),
        ("probation_days", 90, "days", "فترة تجربة غير قابلة للتمديد لمدة 90 يوم\u064bا"),
        ("probation_days", 90, "days", "Non-extendable probation period of 90 days."),
        ("probation_days", 60, "days", "Probation may be extended by 60."),
    ],
)
def test_any_extension_before_the_amount_is_refused(name, value, unit, quote) -> None:
    assert _verify_same(name, value=value, unit=unit, source_text=quote).status == "cannot_verify"


@pytest.mark.parametrize(
    "value,quote",
    [
        (True, "Employer may deduct from salary for loans and no other deductions."),
        (True, "يجوز الخصم من الأجر لسداد القرض ولا يجوز أي خصومات أخرى"),
        (False, "No other deductions are permitted."),
    ],
)
def test_other_deductions_with_a_negation_are_refused(value, quote) -> None:
    assert _verify_same("deductions_permitted", value=value, source_text=quote).status == "cannot_verify"
