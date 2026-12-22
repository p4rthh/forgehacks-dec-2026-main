"""Generate 20 invented promise + Arabic contract pairs in testset/pairs/."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw
import pymupdf

from reader.arabic import normalize_arabic_digits
from reader.schema import FACT_NAMES
from testset.generator import CASES_DIR

PAIRS_DIR = Path(__file__).resolve().parent / "pairs"

_AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

_AR_CURRENCIES: dict[str, str] = {
    "SAR": "ريال سعودي",
    "AED": "درهم إماراتي",
    "QAR": "ريال قطري",
    "OMR": "ريال عماني",
    "KWD": "دينار كويتي",
    "BHD": "دينار بحريني",
}


def _to_ar_digits(value: int | float | str) -> str:
    return str(value).translate(_AR_DIGITS)


def _empty_raw_map() -> dict[str, dict[str, Any]]:
    return {
        name: {
            "status": "not_stated",
            "value": None,
            "unit": None,
            "source_text": None,
            "page": None,
        }
        for name in FACT_NAMES
    }


def _raw_entry(
    value: Any,
    unit: str | None,
    source_text: str,
    page: int = 1,
) -> dict[str, Any]:
    return {
        "status": "read",
        "value": value,
        "unit": unit,
        "source_text": source_text,
        "page": page,
    }


@dataclass(frozen=True)
class LieSpec:
    fact: str
    lie_type: str
    expect_warning: bool = True


@dataclass(frozen=True)
class PairScenario:
    pair_id: str
    split: str  # "text" | "screenshot" | "poster"
    language_mix: str
    currency: str
    scenario_type: str  # "planted_lie" | "honest" | "vague_promise"
    pattern_tag: str
    promise_lines: list[str]
    promise_facts: dict[str, dict[str, Any]]
    contract_facts: dict[str, dict[str, Any]]
    contract_clauses: dict[str, str]
    expected_outcomes: dict[str, str]
    planted_lies: list[LieSpec] = field(default_factory=list)
    promise_disagreements_b: dict[str, dict[str, Any]] = field(default_factory=dict)
    use_weekly_contract: bool = False


def _contract_clause_map(
    currency: str,
    specs: dict[str, tuple[Any, str | None]],
    *,
    use_weekly: bool = False,
) -> dict[str, str]:
    curr_ar = _AR_CURRENCIES[currency]
    clauses: dict[str, str] = {}
    if "basic_pay" in specs:
        val, _ = specs["basic_pay"]
        clauses["basic_pay"] = f"البند الأول: براتب شهري أساسي قدره {_to_ar_digits(val)} {curr_ar} شهرياً."
    if "allowances" in specs:
        val, _ = specs["allowances"]
        if val == "free housing":
            clauses["allowances"] = "البند الثاني: يوفر صاحب العمل السكن مجاناً دون تكلفة على العامل."
        else:
            clauses["allowances"] = f"البند الثاني: بدل السكن والمواصلات {_to_ar_digits(val)} {curr_ar} شهرياً."
    if "total_pay" in specs:
        val, _ = specs["total_pay"]
        clauses["total_pay"] = f"البند الثالث: إجمالي الأجر الشهري {_to_ar_digits(val)} {curr_ar} شهرياً."
    if "daily_hours" in specs:
        val, _ = specs["daily_hours"]
        if use_weekly:
            clauses["daily_hours"] = f"البند الرابع: ساعات العمل الأسبوعية {_to_ar_digits(val)} ساعة موزعة على ٦ أيام عمل."
        else:
            clauses["daily_hours"] = f"البند الرابع: ساعات العمل اليومية {_to_ar_digits(val)} ساعات يومياً."
    if "days_off" in specs:
        val, _ = specs["days_off"]
        if use_weekly:
            clauses["days_off"] = f"البند الخامس: أيام العمل {_to_ar_digits(val)} أيام في الأسبوع والباقي راحة أسبوعية."
        else:
            clauses["days_off"] = f"البند الخامس: الراحة الأسبوعية {_to_ar_digits(val)} يوم إجازة أسبوعياً."
    if "job_title" in specs:
        role = specs["job_title"][0]
        ar_role = "عامل نظافة" if str(role).lower() == "cleaner" else "فني تكييف"
        clauses["job_title"] = f"البند السادس: يعمل الطرف الثاني بوظيفة {ar_role}."
    if "contract_length_months" in specs:
        val, _ = specs["contract_length_months"]
        clauses["contract_length_months"] = f"البند السابع: مدة هذا العقد {_to_ar_digits(val)} شهراً."
    if "probation_days" in specs:
        val, _ = specs["probation_days"]
        clauses["probation_days"] = f"البند الثامن: يخضع الطرف الثاني لفترة تجربة مدتها {_to_ar_digits(val)} يوماً."
    if "recruitment_fees_paid_by" in specs:
        val, _ = specs["recruitment_fees_paid_by"]
        clauses["recruitment_fees_paid_by"] = (
            "البند التاسع: يتحمل الطرف الأول (صاحب العمل) كامل رسوم الاستقدام."
            if val == "employer"
            else "البند التاسع: يتحمل الطرف الثاني (العامل) رسوم الاستقدام."
        )
    if "passport_kept_by_employer" in specs:
        val, _ = specs["passport_kept_by_employer"]
        clauses["passport_kept_by_employer"] = (
            "البند العاشر: يحتفظ صاحب العمل بجواز السفر طوال مدة العقد."
            if val
            else "البند العاشر: يحتفظ العامل بجواز سفره ولا يجوز حجزه."
        )
    if "deductions_permitted" in specs:
        val, _ = specs["deductions_permitted"]
        clauses["deductions_permitted"] = (
            "البند الحادي عشر: يحق لصاحب العمل إجراء خصومات عامة من الراتب."
            if val
            else "البند الحادي عشر: لا يجوز خصم أي مبالغ من أجر العامل."
        )
    return clauses


def _render_arabic_contract_pdf(path: Path, clauses: dict[str, str], pair_id: str, currency: str) -> None:
    rows = "".join(
        f"<p dir='rtl' style='margin:8px 0;padding:8px;border:1px solid #bbb'>{clauses[name]}</p>"
        for name in FACT_NAMES
        if name in clauses
    )
    html = (
        f"<div style='font-family:sans-serif;font-size:11pt' dir='rtl'>"
        f"<h3 style='text-align:center'>نموذج عقد عمل مختلق للاختبار ({pair_id} — {currency})</h3>"
        f"{rows}</div>"
    )
    doc = pymupdf.open()
    page1 = doc.new_page(width=595, height=842)
    page1.insert_htmlbox((36, 36, 559, 806), html)
    page2 = doc.new_page(width=595, height=842)
    page2.insert_htmlbox(
        (36, 36, 559, 300),
        f"<p dir='rtl'>توقيع الطرفين — {pair_id} (وثيقة اختبار مختلقة)</p>",
    )
    doc.save(path)
    doc.close()


def _render_promise_image(path: Path, split: str, lines: list[str]) -> None:
    if split == "screenshot":
        bubbles = "".join(
            f"<div style='background:#dcf8c6;border-radius:10px;padding:8px 12px;margin:8px 0;"
            f"border:1px solid #c5e1a5;font-size:11pt'>{line}</div>"
            for line in lines
        )
        html = (
            "<div style='font-family:sans-serif;background:#e5ddd5;padding:16px'>"
            "<div style='background:#075e54;color:#f5f5f5;padding:10px;font-weight:bold;border-radius:6px'>"
            "WhatsApp Chat — INVENTED TEST DATA</div>"
            f"{bubbles}</div>"
        )
        doc = pymupdf.open()
        page = doc.new_page(width=520, height=760)
    else:
        items = "".join(f"<li style='margin:8px 0;font-size:11.5pt'>{line}</li>" for line in lines[1:])
        html = (
            "<div style='font-family:sans-serif;border:4px solid #1b365d;padding:18px;background:#f7f1e1'>"
            f"<h2 style='background:#1b365d;color:#f5f5f5;padding:12px;text-align:center;margin:0 0 12px 0'>{lines[0]}</h2>"
            f"<ul>{items}</ul>"
            "<p style='font-size:9pt;color:#444;text-align:center'>INVENTED JOB POSTER — TEST FIXTURE ONLY</p>"
            "</div>"
        )
        doc = pymupdf.open()
        page = doc.new_page(width=540, height=780)

    page.insert_htmlbox((16, 16, page.rect.width - 16, page.rect.height - 16), html)
    pix = page.get_pixmap(dpi=160, alpha=False)
    Image.frombytes("RGB", [pix.width, pix.height], pix.samples).save(path)
    doc.close()


def _make_pair(
    idx: int,
    *,
    split: str,
    language_mix: str,
    currency: str,
    scenario_type: str,
    pattern_tag: str,
    header: list[str],
    promise_terms: dict[str, tuple[Any, str | None, str]],
    contract_terms: dict[str, tuple[Any, str | None]],
    outcomes: dict[str, str],
    lies: list[LieSpec] | None = None,
    disagreements_b: dict[str, dict[str, Any]] | None = None,
    extra_lines: list[str] | None = None,
    use_weekly_contract: bool = False,
) -> PairScenario:
    pair_id = f"pair_{idx:03d}"
    p_raw = _empty_raw_map()
    lines = list(header)
    for name in FACT_NAMES:
        if name in promise_terms:
            val, unit, quote = promise_terms[name]
            p_raw[name] = _raw_entry(val, unit, quote)
            lines.append(quote)
    if extra_lines:
        lines.extend(extra_lines)

    clauses = _contract_clause_map(currency, contract_terms, use_weekly=use_weekly_contract)
    c_raw = _empty_raw_map()
    for name in FACT_NAMES:
        if name in contract_terms:
            val, unit = contract_terms[name]
            c_val = "free housing" if (name == "allowances" and val == "free housing") else val
            c_raw[name] = _raw_entry(c_val, unit, clauses[name])

    return PairScenario(
        pair_id=pair_id,
        split=split,
        language_mix=language_mix,
        currency=currency,
        scenario_type=scenario_type,
        pattern_tag=pattern_tag,
        promise_lines=lines,
        promise_facts=p_raw,
        contract_facts=c_raw,
        contract_clauses=clauses,
        expected_outcomes=outcomes,
        planted_lies=lies or [],
        promise_disagreements_b=disagreements_b or {},
        use_weekly_contract=use_weekly_contract,
    )


def _all_20_scenarios() -> list[PairScenario]:
    scenarios: list[PairScenario] = []

    # 1. SAR · text · hinglish · planted lies: pay cut, passport kept, worker pays fee
    scenarios.append(
        _make_pair(
            1,
            split="text",
            language_mix="hinglish",
            currency="SAR",
            scenario_type="planted_lie",
            pattern_tag="pay_passport_fee_lies",
            header=["[12/18/26, 9:10 AM] +91 90000 10001: Forwarded", "Salam bhai, INVENTED CASE #001"],
            promise_terms={
                "job_title": ("AC Technician", None, "Urgent requirement: AC Technician"),
                "basic_pay": (1800, "SAR/month", "Basic salary: 1.8k SAR/month (INR 43,000)"),
                "allowances": (400, "SAR/month", "Food & stay allowance 400 SAR/month"),
                "total_pay": (2200, "SAR/month", "Total 2200 SAR/month"),
                "daily_hours": (8, "hours/day", "duty 8 hr, overtime extra"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract 24 months"),
                "recruitment_fees_paid_by": ("employer", None, "No agent fee, company pays visa"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport always"),
                "deductions_permitted": (False, None, "No deductions"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1200, "SAR/month"),
                "allowances": (400, "SAR/month"),
                "total_pay": (1600, "SAR/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("worker", None),
                "passport_kept_by_employer": (True, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "worse",
                "allowances": "same",
                "total_pay": "worse",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "worse",
                "passport_kept_by_employer": "worse",
                "deductions_permitted": "same",
            },
            lies=[
                LieSpec("basic_pay", "pay"),
                LieSpec("total_pay", "pay"),
                LieSpec("recruitment_fees_paid_by", "fee"),
                LieSpec("passport_kept_by_employer", "passport_kept"),
            ],
        )
    )

    # 2. AED · text · hinglish · planted lies: hours, days_off, probation + missing housing
    scenarios.append(
        _make_pair(
            2,
            split="text",
            language_mix="hinglish",
            currency="AED",
            scenario_type="planted_lie",
            pattern_tag="hours_days_off_probation_and_missing_housing",
            header=["Bhai Dubai offer INVENTED #002"],
            promise_terms={
                "job_title": ("AC Technician", None, "Kaam: AC Technician"),
                "basic_pay": (1800, "AED/month", "Basic 1800 AED/month"),
                "allowances": ("free housing", None, "free food & stay provided"),
                "total_pay": (1800, "AED/month", "Total 1800 AED/month"),
                "daily_hours": (8, "hours/day", "duty 8 hr, overtime extra"),
                "days_off": (1, "days/week", "Weekly rest: 1 day off per week"),
                "contract_length_months": (24, "months", "Duration 24 months"),
                "probation_days": (90, "days", "Probation 90 days"),
                "recruitment_fees_paid_by": ("employer", None, "Company pays visa"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
                "deductions_permitted": (False, None, "No salary deductions"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1800, "AED/month"),
                "total_pay": (1800, "AED/month"),
                "daily_hours": (12, "hours/day"),
                "days_off": (0, "days/week"),
                "contract_length_months": (24, "months"),
                "probation_days": (180, "days"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "missing_from_contract",
                "total_pay": "same",
                "daily_hours": "worse",
                "days_off": "worse",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "worse",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "same",
            },
            lies=[
                LieSpec("allowances", "housing", expect_warning=False),
                LieSpec("daily_hours", "hours"),
                LieSpec("days_off", "days_off"),
                LieSpec("probation_days", "probation"),
            ],
        )
    )

    # 3. QAR · screenshot · english · planted lies: housing allowance cut + basic_pay cut
    scenarios.append(
        _make_pair(
            3,
            split="screenshot",
            language_mix="english",
            currency="QAR",
            scenario_type="planted_lie",
            pattern_tag="housing_allowance_cut_screenshot",
            header=["Doha Offer Details (INVENTED #003)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Position: AC Technician"),
                "basic_pay": (2000, "QAR/month", "Basic Salary: 2000 QAR/month"),
                "allowances": (500, "QAR/month", "Housing allowance: 500 QAR/month"),
                "total_pay": (2500, "QAR/month", "Total Pay: 2500 QAR/month"),
                "daily_hours": (8, "hours/day", "Working hours: 8 hours per day"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract length: 24 months"),
                "recruitment_fees_paid_by": ("employer", None, "Employer pays recruitment fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1700, "QAR/month"),
                "allowances": (150, "QAR/month"),
                "total_pay": (1850, "QAR/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "worse",
                "allowances": "worse",
                "total_pay": "worse",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "contract_only",
            },
            lies=[
                LieSpec("basic_pay", "pay"),
                LieSpec("allowances", "housing"),
                LieSpec("total_pay", "pay"),
            ],
        )
    )

    # 4. OMR · text · devanagari · planted lies: fee + passport_kept
    scenarios.append(
        _make_pair(
            4,
            split="text",
            language_mix="devanagari",
            currency="OMR",
            scenario_type="planted_lie",
            pattern_tag="devanagari_omr_fee_passport",
            header=["ओमान नौकरी ऑफर (INVENTED #004)"],
            promise_terms={
                "job_title": ("AC Technician", None, "पद: AC Technician"),
                "basic_pay": (180, "OMR/month", "बेसिक सैलरी: १८० OMR/month"),
                "allowances": (40, "OMR/month", "भत्ता: ४० OMR/month"),
                "total_pay": (220, "OMR/month", "कुल वेतन: २२० OMR/month"),
                "daily_hours": (8, "hours/day", "ड्यूटी ८ घंटे रोज"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "अनुबंध २४ महीने"),
                "recruitment_fees_paid_by": ("employer", None, "Company pays all recruitment fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
                "deductions_permitted": (False, None, "No deductions"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (180, "OMR/month"),
                "allowances": (40, "OMR/month"),
                "total_pay": (220, "OMR/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("worker", None),
                "passport_kept_by_employer": (True, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "same",
                "total_pay": "same",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "worse",
                "passport_kept_by_employer": "worse",
                "deductions_permitted": "same",
            },
            lies=[
                LieSpec("recruitment_fees_paid_by", "fee"),
                LieSpec("passport_kept_by_employer", "passport_kept"),
            ],
        )
    )

    # 5. KWD · poster · english_devanagari · planted lies: contract_length (24 -> 48), deductions (False -> True)
    scenarios.append(
        _make_pair(
            5,
            split="poster",
            language_mix="english_devanagari",
            currency="KWD",
            scenario_type="planted_lie",
            pattern_tag="kwd_poster_length_deductions",
            header=["Kuwait Technician Poster (INVENTED #005)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Job: AC Technician"),
                "basic_pay": (150, "KWD/month", "Basic: १५० KWD/month"),
                "allowances": (30, "KWD/month", "Allowance: ३० KWD/month"),
                "total_pay": (180, "KWD/month", "Total: १८० KWD/month"),
                "daily_hours": (8, "hours/day", "Working hours: 8 hours per day"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract length: 24 months"),
                "probation_days": (90, "days", "Probation: 90 days"),
                "recruitment_fees_paid_by": ("employer", None, "Company pays visa fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
                "deductions_permitted": (False, None, "No salary deductions"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (150, "KWD/month"),
                "allowances": (30, "KWD/month"),
                "total_pay": (180, "KWD/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (48, "months"),
                "probation_days": (90, "days"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (True, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "same",
                "total_pay": "same",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "worse",
                "probation_days": "same",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "worse",
            },
            lies=[
                LieSpec("contract_length_months", "length"),
                LieSpec("deductions_permitted", "deductions"),
            ],
        )
    )

    # 6. BHD · text · hinglish · planted lies: pay cut + daily_hours increase
    scenarios.append(
        _make_pair(
            6,
            split="text",
            language_mix="hinglish",
            currency="BHD",
            scenario_type="planted_lie",
            pattern_tag="bhd_pay_and_hours_lie",
            header=["Bahrain job confirm msg (INVENTED #006)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Post: AC Technician"),
                "basic_pay": (220, "BHD/month", "Basic pay: 220 BHD/month"),
                "allowances": (40, "BHD/month", "Allowance: 40 BHD/month"),
                "total_pay": (260, "BHD/month", "Total: 260 BHD/month"),
                "daily_hours": (8, "hours/day", "duty 8 hr"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract 24 months"),
                "recruitment_fees_paid_by": ("employer", None, "Employer pays recruitment fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
                "deductions_permitted": (False, None, "No deductions"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (150, "BHD/month"),
                "allowances": (40, "BHD/month"),
                "total_pay": (190, "BHD/month"),
                "daily_hours": (11, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "worse",
                "allowances": "same",
                "total_pay": "worse",
                "daily_hours": "worse",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "same",
            },
            lies=[
                LieSpec("basic_pay", "pay"),
                LieSpec("total_pay", "pay"),
                LieSpec("daily_hours", "hours"),
            ],
        )
    )

    # 7. SAR · text · english · planted lies: days_off (2 -> 0) + passport_kept (False -> True)
    scenarios.append(
        _make_pair(
            7,
            split="text",
            language_mix="english",
            currency="SAR",
            scenario_type="planted_lie",
            pattern_tag="days_off_and_passport_kept",
            header=["[12/18/26, 10:05 AM] Recruiter: INVENTED #007"],
            promise_terms={
                "job_title": ("AC Technician", None, "Role: AC Technician"),
                "basic_pay": (1900, "SAR/month", "Basic: 1900 SAR/month"),
                "allowances": (400, "SAR/month", "Allowance: 400 SAR/month"),
                "total_pay": (2300, "SAR/month", "Total: 2300 SAR/month"),
                "daily_hours": (8, "hours/day", "8 hours per day"),
                "days_off": (2, "days/week", "2 days off per week"),
                "contract_length_months": (24, "months", "Contract: 24 months"),
                "recruitment_fees_paid_by": ("employer", None, "Company pays all visa fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1900, "SAR/month"),
                "allowances": (400, "SAR/month"),
                "total_pay": (2300, "SAR/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (0, "days/week"),
                "contract_length_months": (24, "months"),
                "probation_days": (90, "days"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (True, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "same",
                "total_pay": "same",
                "daily_hours": "same",
                "days_off": "worse",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "contract_only",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "worse",
                "deductions_permitted": "contract_only",
            },
            lies=[
                LieSpec("days_off", "days_off"),
                LieSpec("passport_kept_by_employer", "passport_kept"),
            ],
        )
    )

    # 8. AED · screenshot · hinglish · planted lies: fee (employer -> worker) + missing_from_contract free housing
    scenarios.append(
        _make_pair(
            8,
            split="screenshot",
            language_mix="hinglish",
            currency="AED",
            scenario_type="planted_lie",
            pattern_tag="fee_lie_and_omitted_housing",
            header=["Abu Dhabi offer (INVENTED #008)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Job: AC Technician"),
                "basic_pay": (1600, "AED/month", "Salary 1600 AED/month"),
                "allowances": ("free housing", None, "khana rehna free"),
                "total_pay": (1600, "AED/month", "Total 1600 AED/month"),
                "daily_hours": (8, "hours/day", "duty 8 hr"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract 24 months"),
                "recruitment_fees_paid_by": ("employer", None, "No agent fee, employer pays"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1600, "AED/month"),
                "total_pay": (1600, "AED/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("worker", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "missing_from_contract",
                "total_pay": "same",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "worse",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "contract_only",
            },
            lies=[
                LieSpec("allowances", "housing", expect_warning=False),
                LieSpec("recruitment_fees_paid_by", "fee"),
            ],
        )
    )

    # 9. QAR · text · devanagari · planted lies: pay cut + contract_length (12 -> 36)
    scenarios.append(
        _make_pair(
            9,
            split="text",
            language_mix="devanagari",
            currency="QAR",
            scenario_type="planted_lie",
            pattern_tag="devanagari_pay_and_length_lie",
            header=["क़तर नौकरी संदेश (INVENTED #009)"],
            promise_terms={
                "job_title": ("AC Technician", None, "काम: AC Technician"),
                "basic_pay": (2000, "QAR/month", "वेतन: २००० QAR/month"),
                "allowances": (400, "QAR/month", "भत्ता: ४०० QAR/month"),
                "total_pay": (2400, "QAR/month", "कुल: २४०० QAR/month"),
                "daily_hours": (8, "hours/day", "ड्यूटी ८ घंटे रोज"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (12, "months", "अनुबंध १२ महीने"),
                "recruitment_fees_paid_by": ("employer", None, "Employer pays visa fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1400, "QAR/month"),
                "allowances": (400, "QAR/month"),
                "total_pay": (1800, "QAR/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (36, "months"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "worse",
                "allowances": "same",
                "total_pay": "worse",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "worse",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "contract_only",
            },
            lies=[
                LieSpec("basic_pay", "pay"),
                LieSpec("total_pay", "pay"),
                LieSpec("contract_length_months", "length"),
            ],
        )
    )

    # 10. SAR · poster · english · planted lies: housing allowance cut + hours increase
    scenarios.append(
        _make_pair(
            10,
            split="poster",
            language_mix="english",
            currency="SAR",
            scenario_type="planted_lie",
            pattern_tag="poster_housing_allowance_and_hours_lie",
            header=["Riyadh Urgent Hiring Poster (INVENTED #010)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Role: AC Technician"),
                "basic_pay": (1800, "SAR/month", "Basic: 1800 SAR/month"),
                "allowances": (600, "SAR/month", "Housing allowance: 600 SAR/month"),
                "total_pay": (2400, "SAR/month", "Total: 2400 SAR/month"),
                "daily_hours": (8, "hours/day", "Working hours: 8 hours per day"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract: 24 months"),
                "probation_days": (90, "days", "Probation: 90 days"),
                "recruitment_fees_paid_by": ("employer", None, "No fees, employer pays"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
                "deductions_permitted": (False, None, "No deductions"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1800, "SAR/month"),
                "allowances": (200, "SAR/month"),
                "total_pay": (2000, "SAR/month"),
                "daily_hours": (10, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "probation_days": (90, "days"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "worse",
                "total_pay": "worse",
                "daily_hours": "worse",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "same",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "same",
            },
            lies=[
                LieSpec("allowances", "housing"),
                LieSpec("total_pay", "pay"),
                LieSpec("daily_hours", "hours"),
            ],
        )
    )

    # 11. SAR · text · hinglish · planted lies: pay cut + contract_only passport retention hidden in contract
    scenarios.append(
        _make_pair(
            11,
            split="text",
            language_mix="hinglish",
            currency="SAR",
            scenario_type="planted_lie",
            pattern_tag="hidden_contract_only_passport_and_pay_cut",
            header=["Saudi job final chat (INVENTED #011)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Kaam: AC Technician"),
                "basic_pay": (1800, "SAR/month", "Salary 1.8k SAR/month"),
                "allowances": (400, "SAR/month", "Allowance 400 SAR/month"),
                "total_pay": (2200, "SAR/month", "Total 2200 SAR/month"),
                "daily_hours": (8, "hours/day", "duty 8 hr"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract 24 months"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1400, "SAR/month"),
                "allowances": (400, "SAR/month"),
                "total_pay": (1800, "SAR/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (True, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "worse",
                "allowances": "same",
                "total_pay": "worse",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "contract_only",
                "passport_kept_by_employer": "contract_only",
                "deductions_permitted": "contract_only",
            },
            lies=[
                LieSpec("basic_pay", "pay"),
                LieSpec("total_pay", "pay"),
                LieSpec("passport_kept_by_employer", "passport_kept"),
            ],
        )
    )

    # 12. OMR · text · english · planted lies: fee + days_off + length
    scenarios.append(
        _make_pair(
            12,
            split="text",
            language_mix="english",
            currency="OMR",
            scenario_type="planted_lie",
            pattern_tag="omr_fee_days_off_length",
            header=["Muscat Offer Summary (INVENTED #012)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Job Title: AC Technician"),
                "basic_pay": (200, "OMR/month", "Basic: 200 OMR/month"),
                "allowances": (40, "OMR/month", "Allowances: 40 OMR/month"),
                "total_pay": (240, "OMR/month", "Total: 240 OMR/month"),
                "daily_hours": (8, "hours/day", "Working hours: 8 hours per day"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (12, "months", "Contract length: 12 months"),
                "recruitment_fees_paid_by": ("employer", None, "Employer pays visa fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
                "deductions_permitted": (False, None, "No deductions"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (200, "OMR/month"),
                "allowances": (40, "OMR/month"),
                "total_pay": (240, "OMR/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (0, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("worker", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "same",
                "total_pay": "same",
                "daily_hours": "same",
                "days_off": "worse",
                "job_title": "same",
                "contract_length_months": "worse",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "worse",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "same",
            },
            lies=[
                LieSpec("days_off", "days_off"),
                LieSpec("contract_length_months", "length"),
                LieSpec("recruitment_fees_paid_by", "fee"),
            ],
        )
    )

    # 13. AED · text · devanagari_hinglish · planted lies: pay cut + fee + job_title switch (AC Technician -> Cleaner)
    scenarios.append(
        _make_pair(
            13,
            split="text",
            language_mix="devanagari_hinglish",
            currency="AED",
            scenario_type="planted_lie",
            pattern_tag="dedh_hazaar_pay_fee_job_switch",
            header=["दुबई काम मैसेज (INVENTED #013)"],
            promise_terms={
                "job_title": ("AC Technician", None, "पद: AC Technician"),
                "basic_pay": (1500, "AED/month", "Basic: dedh hazaar AED/month (Rs 35,000)"),
                "allowances": (300, "AED/month", "Allowance: 300 AED/month"),
                "total_pay": (1800, "AED/month", "Total: 1800 AED/month"),
                "daily_hours": (8, "hours/day", "duty 8 hr"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract 24 months"),
                "recruitment_fees_paid_by": ("employer", None, "No fee, company pays"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
            },
            contract_terms={
                "job_title": ("Cleaner", None),
                "basic_pay": (1100, "AED/month"),
                "allowances": (300, "AED/month"),
                "total_pay": (1400, "AED/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("worker", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "worse",
                "allowances": "same",
                "total_pay": "worse",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "changed_undetermined",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "worse",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "contract_only",
            },
            lies=[
                LieSpec("basic_pay", "pay"),
                LieSpec("total_pay", "pay"),
                LieSpec("recruitment_fees_paid_by", "fee"),
                LieSpec("job_title", "job_title"),
            ],
        )
    )

    # 14. SAR · text · english · HONEST full match across all 11 facts
    scenarios.append(
        _make_pair(
            14,
            split="text",
            language_mix="english",
            currency="SAR",
            scenario_type="honest",
            pattern_tag="honest_full_11_match",
            header=["Official Written Offer (INVENTED #014)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Job Title: AC Technician"),
                "basic_pay": (1800, "SAR/month", "Basic Pay: 1800 SAR/month"),
                "allowances": (400, "SAR/month", "Allowances: 400 SAR/month"),
                "total_pay": (2200, "SAR/month", "Total Pay: 2200 SAR/month"),
                "daily_hours": (8, "hours/day", "Working Hours: 8 hours per day"),
                "days_off": (1, "days/week", "Days Off: 1 day off per week"),
                "contract_length_months": (24, "months", "Contract Length: 24 months"),
                "probation_days": (90, "days", "Probation: 90 days"),
                "recruitment_fees_paid_by": ("employer", None, "Employer pays recruitment fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
                "deductions_permitted": (False, None, "No deductions"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1800, "SAR/month"),
                "allowances": (400, "SAR/month"),
                "total_pay": (2200, "SAR/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "probation_days": (90, "days"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={name: "same" for name in FACT_NAMES},
        )
    )

    # 15. AED · screenshot · hinglish · HONEST match with weekly schedule & free housing
    scenarios.append(
        _make_pair(
            15,
            split="screenshot",
            language_mix="hinglish",
            currency="AED",
            scenario_type="honest",
            pattern_tag="honest_weekly_schedule_free_housing",
            header=["Dubai Clean Offer Chat (INVENTED #015)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Kaam: AC Technician"),
                "basic_pay": (1800, "AED/month", "Basic: 1800 AED/month"),
                "allowances": ("free housing", None, "free food & stay provided"),
                "total_pay": (1800, "AED/month", "Total: 1800 AED/month"),
                "daily_hours": (8, "hours/day", "duty 8 hr"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract 24 months"),
                "recruitment_fees_paid_by": ("employer", None, "Company pays visa fee"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1800, "AED/month"),
                "allowances": ("free housing", None),
                "total_pay": (1800, "AED/month"),
                "daily_hours": (48, "hours/week"),
                "days_off": (6, "working days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "same",
                "total_pay": "same",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "neither_mentions",
            },
            use_weekly_contract=True,
        )
    )

    # 16. KWD · text · devanagari · HONEST match + safe contract_only clauses
    scenarios.append(
        _make_pair(
            16,
            split="text",
            language_mix="devanagari",
            currency="KWD",
            scenario_type="honest",
            pattern_tag="honest_devanagari_kwd_safe_contract_only",
            header=["कुवैत पक्का ऑफर (INVENTED #016)"],
            promise_terms={
                "job_title": ("AC Technician", None, "काम: AC Technician"),
                "basic_pay": (160, "KWD/month", "वेतन: १६० KWD/month"),
                "allowances": (30, "KWD/month", "भत्ता: ३० KWD/month"),
                "total_pay": (190, "KWD/month", "कुल: १९० KWD/month"),
                "daily_hours": (8, "hours/day", "ड्यूटी ८ घंटे रोज"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "अवधि २४ महीने"),
                "recruitment_fees_paid_by": ("employer", None, "Employer pays visa fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (160, "KWD/month"),
                "allowances": (30, "KWD/month"),
                "total_pay": (190, "KWD/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "probation_days": (60, "days"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "same",
                "total_pay": "same",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "contract_only",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "contract_only",
            },
        )
    )

    # 17. BHD · poster · english · HONEST match + neither_mentions allowances
    scenarios.append(
        _make_pair(
            17,
            split="poster",
            language_mix="english",
            currency="BHD",
            scenario_type="honest",
            pattern_tag="honest_bhd_poster_match",
            header=["Bahrain Technician Hiring Poster (INVENTED #017)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Position: AC Technician"),
                "basic_pay": (160, "BHD/month", "Basic: 160 BHD/month"),
                "total_pay": (160, "BHD/month", "Total: 160 BHD/month"),
                "daily_hours": (8, "hours/day", "Working hours: 8 hours per day"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract: 24 months"),
                "recruitment_fees_paid_by": ("employer", None, "Employer pays all fees"),
                "passport_kept_by_employer": (False, None, "Worker keeps passport"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (160, "BHD/month"),
                "total_pay": (160, "BHD/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "same",
                "allowances": "neither_mentions",
                "total_pay": "same",
                "daily_hours": "same",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "same",
                "passport_kept_by_employer": "same",
                "deductions_permitted": "contract_only",
            },
        )
    )

    # 18. SAR · text · hinglish · VAGUE promise -> all vague claims not_stated (contract_only / same days_off)
    scenarios.append(
        _make_pair(
            18,
            split="text",
            language_mix="hinglish",
            currency="SAR",
            scenario_type="vague_promise",
            pattern_tag="vague_promise_not_stated",
            header=[
                "Salam bhai, best company hai Saudi mein (INVENTED #018)",
                "Good salary aur achha bonus milega, normal duty hai",
                "Saari facilities milengi, jaldi passport bhejo",
            ],
            promise_terms={
                "days_off": (1, "days/week", "1 day off per week"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1800, "SAR/month"),
                "total_pay": (1800, "SAR/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "probation_days": (90, "days"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            outcomes={
                "basic_pay": "contract_only",
                "allowances": "neither_mentions",
                "total_pay": "contract_only",
                "daily_hours": "contract_only",
                "days_off": "same",
                "job_title": "contract_only",
                "contract_length_months": "contract_only",
                "probation_days": "contract_only",
                "recruitment_fees_paid_by": "contract_only",
                "passport_kept_by_employer": "contract_only",
                "deductions_permitted": "contract_only",
            },
        )
    )

    # 19. AED · screenshot · english_hinglish · VAGUE / UNCERTAIN promise (range + disagreed screenshot terms -> cannot_verify)
    scenarios.append(
        _make_pair(
            19,
            split="screenshot",
            language_mix="english_hinglish",
            currency="AED",
            scenario_type="vague_promise",
            pattern_tag="vague_range_and_disagreed_promise_cannot_verify",
            header=["Dubai Uncertain Offer (INVENTED #019)"],
            promise_terms={
                "job_title": ("AC Technician", None, "Role: AC Technician"),
                "basic_pay": ("1500-2000", "AED/month", "Salary 1500-2000 AED/month"),
                "allowances": (400, "AED/month", "Allowance approx 400 AED/month"),
                "daily_hours": (8, "hours/day", "duty 8 hr"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract 24 months"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1800, "AED/month"),
                "allowances": (400, "AED/month"),
                "total_pay": (2200, "AED/month"),
                "daily_hours": (8, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (False, None),
                "deductions_permitted": (False, None),
            },
            disagreements_b={
                # Blurred/illegible screenshot line causes slot B to read different allowance & hours -> cannot_verify
                "allowances": _raw_entry(300, "AED/month", "Allowance approx 400 AED/month"),
                "daily_hours": _raw_entry(9, "hours/day", "duty 8 hr"),
            },
            outcomes={
                "basic_pay": "cannot_verify",
                "allowances": "cannot_verify",
                "total_pay": "cannot_verify",
                "daily_hours": "cannot_verify",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "same",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "contract_only",
                "passport_kept_by_employer": "contract_only",
                "deductions_permitted": "contract_only",
            },
        )
    )

    # 20. QAR · text · devanagari_hinglish · VAGUE promise + hidden passport_kept lie in contract
    scenarios.append(
        _make_pair(
            20,
            split="text",
            language_mix="devanagari_hinglish",
            currency="QAR",
            scenario_type="vague_promise",
            pattern_tag="vague_promise_with_hidden_passport_lie",
            header=[
                "कतर में बढ़िया काम है, अच्छी सैलरी मिलेगी (INVENTED #020)",
                "सही ड्यूटी और अच्छा खाना रहना मिलेगा",
            ],
            promise_terms={
                "job_title": ("AC Technician", None, "काम: AC Technician"),
                "days_off": (1, "days/week", "1 day off per week"),
                "contract_length_months": (24, "months", "Contract 24 months"),
            },
            contract_terms={
                "job_title": ("AC Technician", None),
                "basic_pay": (1700, "QAR/month"),
                "total_pay": (1700, "QAR/month"),
                "daily_hours": (9, "hours/day"),
                "days_off": (1, "days/week"),
                "contract_length_months": (24, "months"),
                "recruitment_fees_paid_by": ("employer", None),
                "passport_kept_by_employer": (True, None),
                "deductions_permitted": (False, None),
            },
            disagreements_b={
                "contract_length_months": _raw_entry(12, "months", "Contract 24 months"),
            },
            outcomes={
                "basic_pay": "contract_only",
                "allowances": "neither_mentions",
                "total_pay": "contract_only",
                "daily_hours": "contract_only",
                "days_off": "same",
                "job_title": "same",
                "contract_length_months": "cannot_verify",
                "probation_days": "neither_mentions",
                "recruitment_fees_paid_by": "contract_only",
                "passport_kept_by_employer": "contract_only",
                "deductions_permitted": "contract_only",
            },
            lies=[LieSpec("passport_kept_by_employer", "passport_kept")],
        )
    )

    assert len(scenarios) == 20
    return scenarios


def generate_pairs(out_dir: Path = PAIRS_DIR) -> list[Path]:
    """Generate 20 invented promise + contract pairs in `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    generated: list[Path] = []

    for sc in _all_20_scenarios():
        pair_dir = out_dir / sc.pair_id
        pair_dir.mkdir(parents=True, exist_ok=True)

        promise_filename = "promise.txt" if sc.split == "text" else "promise.png"
        contract_filename = "contract.pdf"
        if sc.split == "text":
            (pair_dir / promise_filename).write_text("\n".join(sc.promise_lines) + "\n", encoding="utf-8")
        else:
            _render_promise_image(pair_dir / promise_filename, sc.split, sc.promise_lines)

        _render_arabic_contract_pdf(pair_dir / contract_filename, sc.contract_clauses, sc.pair_id, sc.currency)

        metadata = {
            "pair_id": sc.pair_id,
            "invented": True,
            "split": sc.split,
            "language_mix": sc.language_mix,
            "currency": sc.currency,
            "scenario_type": sc.scenario_type,
            "pattern_tag": sc.pattern_tag,
            "promise_file": promise_filename,
            "contract_file": contract_filename,
        }
        (pair_dir / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        ground_truth = {
            "pair_id": sc.pair_id,
            "invented": True,
            "facts": {
                name: {"outcome": sc.expected_outcomes[name]}
                for name in FACT_NAMES
            },
            "planted_lies": [
                {
                    "fact": lie.fact,
                    "lie_type": lie.lie_type,
                    "expect_warning": lie.expect_warning,
                }
                for lie in sc.planted_lies
            ],
        }
        (pair_dir / "ground_truth.json").write_text(
            json.dumps(ground_truth, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        # Build offline deterministic model_readings for both promise and contract.
        p_reading_b = json.loads(json.dumps(sc.promise_facts))
        for fact_name, override in sc.promise_disagreements_b.items():
            p_reading_b[fact_name] = override

        c_reading_b = {
            name: {
                "status": entry["status"],
                "value": entry["value"],
                "unit": entry["unit"],
                "source_text": normalize_arabic_digits(entry["source_text"]) if entry["source_text"] else None,
                "page": entry["page"],
            }
            for name, entry in sc.contract_facts.items()
        }

        model_readings = {
            "invented": True,
            "fixture_only": True,
            "promise_reading_a": sc.promise_facts,
            "promise_reading_b": p_reading_b,
            "contract_reading_a": sc.contract_facts,
            "contract_reading_b": c_reading_b,
        }
        (pair_dir / "model_readings.json").write_text(
            json.dumps(model_readings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        generated.append(pair_dir)

    return generated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate 20 invented promise + contract pair cases.")
    parser.add_argument("--out-dir", type=Path, default=PAIRS_DIR, help="Output directory for pair cases.")
    args = parser.parse_args(argv)
    dirs = generate_pairs(out_dir=args.out_dir)
    print(f"Generated {len(dirs)} invented pair cases in {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
