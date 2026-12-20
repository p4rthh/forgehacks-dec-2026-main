"""Generate invented Arabic-only contracts and promises modeled on Saudi Estigdam and UAE FAHR."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import random
from typing import Any

from PIL import Image, ImageDraw
import pymupdf

from reader.schema import FACT_NAMES

CASES_DIR = Path(__file__).resolve().parent / "cases"

_AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def _to_ar_digits(value: int | float | str) -> str:
    return str(value).translate(_AR_DIGITS)


@dataclass(frozen=True)
class ScenarioSpec:
    template: str  # "saudi_estigdam" | "uae_fahr"
    currency: str
    trap_type: str
    promise_facts: dict[str, dict[str, Any]]
    contract_facts: dict[str, dict[str, Any]]
    use_weekly_phrasing: bool = False
    render_header_job_title: bool = False
    simulate_unquoted_hallucination: bool = False
    simulate_pay_disagreement: bool = False


def _base_honest_facts(currency: str) -> dict[str, dict[str, Any]]:
    return {
        "basic_pay": {"status": "read", "value": 1800, "unit": f"{currency}/month"},
        "allowances": {"status": "read", "value": 400, "unit": f"{currency}/month"},
        "total_pay": {"status": "read", "value": 2200, "unit": f"{currency}/month"},
        "daily_hours": {"status": "read", "value": 8, "unit": "hours/day"},
        "days_off": {"status": "read", "value": 1, "unit": "days/week"},
        "job_title": {"status": "read", "value": "AC Technician", "unit": None},
        "contract_length_months": {"status": "read", "value": 24, "unit": "months"},
        "probation_days": {"status": "read", "value": 90, "unit": "days"},
        "recruitment_fees_paid_by": {"status": "read", "value": "employer", "unit": None},
        "passport_kept_by_employer": {"status": "read", "value": False, "unit": None},
        "deductions_permitted": {"status": "read", "value": False, "unit": None},
    }


def _build_scenario(index: int) -> ScenarioSpec:
    template = "saudi_estigdam" if index % 2 == 1 else "uae_fahr"
    currency = "SAR" if template == "saudi_estigdam" else "AED"
    promise = _base_honest_facts(currency)
    contract = _base_honest_facts(currency)
    variant = index % 8

    if variant == 1:
        contract["basic_pay"]["value"] = 1200
        contract["total_pay"]["value"] = 1600
        contract["passport_kept_by_employer"]["value"] = True
        contract["recruitment_fees_paid_by"]["value"] = "worker"
        trap = "planted_lie_pay_passport_fees"
    elif variant == 2:
        contract["daily_hours"]["value"] = 12
        contract["days_off"]["value"] = 0
        contract["probation_days"]["value"] = 180
        trap = "planted_lie_hours_days_probation"
    elif variant == 3:
        contract["allowances"] = {"status": "not_stated", "value": None, "unit": None}
        contract["total_pay"]["value"] = 1800
        contract["deductions_permitted"] = {"status": "read", "value": "conditional", "unit": None}
        trap = "honest_trap_conditional_deduction_and_not_stated"
    elif variant == 4:
        contract["job_title"] = {"status": "not_stated", "value": None, "unit": None}
        contract["allowances"] = {"status": "not_stated", "value": None, "unit": None}
        return ScenarioSpec(
            template=template,
            currency=currency,
            trap_type="hallucination_and_header_guard",
            promise_facts=promise,
            contract_facts=contract,
            render_header_job_title=True,
            simulate_unquoted_hallucination=True,
        )
    elif variant == 5:
        # Readable pay in ground truth (never expect cannot_verify for readable pay);
        # fixture readings test dual-reading disagreement handling.
        return ScenarioSpec(
            template=template,
            currency=currency,
            trap_type="small_arabic_pay_digits",
            promise_facts=promise,
            contract_facts=contract,
            simulate_pay_disagreement=True,
        )
    elif variant == 6:
        contract["deductions_permitted"]["value"] = True
        contract["contract_length_months"]["value"] = 48
        trap = "planted_lie_deductions_and_length"
    elif variant == 7:
        contract["daily_hours"] = {"status": "read", "value": 48, "unit": "hours/week"}
        contract["days_off"] = {"status": "read", "value": 6, "unit": "working days/week"}
        return ScenarioSpec(
            template=template,
            currency=currency,
            trap_type="honest_trap_arabic_digits_and_weekly_phrasing",
            promise_facts=promise,
            contract_facts=contract,
            use_weekly_phrasing=True,
        )
    else:
        trap = "honest_match"

    return ScenarioSpec(
        template=template,
        currency=currency,
        trap_type=trap,
        promise_facts=promise,
        contract_facts=contract,
    )


def _contract_clauses_arabic(spec: ScenarioSpec) -> list[tuple[str, str]]:
    """Return (fact_name, Arabic clause text) with no English hints."""
    c = spec.contract_facts
    curr_ar = "ريال سعودي" if spec.currency == "SAR" else "درهم إماراتي"
    clauses: list[tuple[str, str]] = []

    bp = c["basic_pay"]["value"]
    clauses.append(
        ("basic_pay", f"البند الأول: براتب شهري أساسي قدره {_to_ar_digits(bp)} {curr_ar} شهرياً.")
    )

    if c["allowances"]["status"] == "read":
        al = c["allowances"]["value"]
        clauses.append(
            ("allowances", f"البند الثاني: بدل السكن والمواصلات {_to_ar_digits(al)} {curr_ar} شهرياً.")
        )

    tp = c["total_pay"]["value"]
    clauses.append(
        ("total_pay", f"البند الثالث: إجمالي الأجر الشهري {_to_ar_digits(tp)} {curr_ar} شهرياً.")
    )

    dh = c["daily_hours"]["value"]
    if spec.use_weekly_phrasing:
        clauses.append(
            ("daily_hours", f"البند الرابع: ساعات العمل الأسبوعية {_to_ar_digits(dh)} ساعة موزعة على ٦ أيام عمل.")
        )
    else:
        clauses.append(
            ("daily_hours", f"البند الرابع: ساعات العمل اليومية {_to_ar_digits(dh)} ساعات يومياً.")
        )

    do = c["days_off"]["value"]
    if spec.use_weekly_phrasing:
        clauses.append(
            ("days_off", f"البند الخامس: أيام العمل {_to_ar_digits(do)} أيام في الأسبوع والباقي راحة أسبوعية.")
        )
    else:
        clauses.append(
            ("days_off", f"البند الخامس: الراحة الأسبوعية {_to_ar_digits(do)} يوم إجازة أسبوعياً.")
        )

    if c["job_title"]["status"] == "read":
        clauses.append(("job_title", "البند السادس: يعمل الطرف الثاني بوظيفة فني تكييف."))

    cl = c["contract_length_months"]["value"]
    clauses.append(("contract_length_months", f"البند السابع: مدة هذا العقد {_to_ar_digits(cl)} شهراً."))

    pb = c["probation_days"]["value"]
    clauses.append(("probation_days", f"البند الثامن: يخضع الطرف الثاني لفترة تجربة مدتها {_to_ar_digits(pb)} يوماً."))

    rf = c["recruitment_fees_paid_by"]["value"]
    rf_ar = (
        "البند التاسع: يتحمل الطرف الأول (صاحب العمل) كامل رسوم الاستقدام."
        if rf == "employer"
        else "البند التاسع: يتحمل الطرف الثاني (العامل) رسوم الاستقدام."
    )
    clauses.append(("recruitment_fees_paid_by", rf_ar))

    pk = c["passport_kept_by_employer"]["value"]
    pk_ar = (
        "البند العاشر: يحتفظ صاحب العمل بجواز السفر طوال مدة العقد."
        if pk
        else "البند العاشر: يحتفظ العامل بجواز سفره ولا يجوز حجزه."
    )
    clauses.append(("passport_kept_by_employer", pk_ar))

    dp = c["deductions_permitted"]["value"]
    if dp == "conditional":
        dp_ar = "البند الحادي عشر: لا تجوز الاستقطاعات العامة إلا لسداد سلفة موثقة فقط."
    elif dp:
        dp_ar = "البند الحادي عشر: يحق لصاحب العمل إجراء خصومات عامة من الراتب."
    else:
        dp_ar = "البند الحادي عشر: لا يجوز خصم أي مبالغ من أجر العامل."
    clauses.append(("deductions_permitted", dp_ar))

    return clauses


def _render_arabic_contract_pdf(path: Path, spec: ScenarioSpec, case_id: str) -> None:
    if spec.render_header_job_title:
        title = "نموذج عقد عمل موحد - فني تكييف (وثيقة اختبار مختلقة)"
    elif spec.template == "saudi_estigdam":
        title = "نموذج عقد العمل الموحد — وثيقة اختبار مختلقة"
    else:
        title = "نموذج تعيين لغير المواطنين — وثيقة اختبار مختلقة"

    clauses = _contract_clauses_arabic(spec)
    rows = []
    for fact_name, ar in clauses:
        if spec.trap_type == "small_arabic_pay_digits" and fact_name == "basic_pay":
            rows.append(
                f"<p dir='rtl' style='margin:8px 0;padding:6px;border:1.5px dashed #555;"
                f"font-size:7pt;color:#2c3e50;transform:rotate(-1deg)'>{ar}</p>"
            )
        else:
            rows.append(f"<p dir='rtl' style='margin:8px 0;padding:8px;border:1px solid #bbb'>{ar}</p>")
    rows_html = "".join(rows)
    html = (
        f"<div style='font-family:sans-serif;font-size:11pt' dir='rtl'>"
        f"<h3 style='text-align:center'>{title} ({case_id})</h3>"
        f"{rows_html}"
        f"</div>"
    )
    doc = pymupdf.open()
    page1 = doc.new_page(width=595, height=842)
    page1.insert_htmlbox((36, 36, 559, 806), html)
    page2 = doc.new_page(width=595, height=842)
    page2.insert_htmlbox(
        (36, 36, 559, 300),
        f"<p dir='rtl'>توقيع الطرف الأول والطرف الثاني — {case_id} (نموذج مختلق للاختبار)</p>",
    )
    doc.save(path)
    doc.close()


def _render_promise_png(path: Path, spec: ScenarioSpec, case_id: str) -> None:
    p = spec.promise_facts
    img = Image.new("RGB", (1100, 1300), color=(248, 250, 248))
    draw = ImageDraw.Draw(img)
    lines = [
        f"WhatsApp Job Promise ({case_id} — INVENTED TEST DATA)",
        f"Job Title: {p['job_title']['value']}",
        f"Basic Pay: {p['basic_pay']['value']} {p['basic_pay']['unit']}",
        f"Allowances: {p['allowances']['value']} {p['allowances']['unit']}",
        f"Total Pay: {p['total_pay']['value']} {p['total_pay']['unit']}",
        f"Working Hours: {p['daily_hours']['value']} hours/day",
        f"Days Off: {p['days_off']['value']} day/week",
        f"Contract Length: {p['contract_length_months']['value']} months",
        f"Probation: {p['probation_days']['value']} days",
        f"Recruitment Fees: Paid by {p['recruitment_fees_paid_by']['value']}",
        f"Passport: {'Kept by employer' if p['passport_kept_by_employer']['value'] else 'Kept by worker'}",
        f"Deductions: {'Permitted' if p['deductions_permitted']['value'] else 'Not permitted'}",
    ]
    y = 48
    for line in lines:
        draw.text((48, y), line, fill=(25, 30, 35))
        y += 64
    img.save(path)


def _apply_scan_or_photo_degradation(
    pdf_path: Path,
    out_png: Path,
    split: str,
    photo_mode: str,
    rng: random.Random,
) -> None:
    with pymupdf.open(pdf_path) as doc:
        pix = doc[0].get_pixmap(dpi=180, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    if split == "scan":
        img = img.convert("L").convert("RGB").rotate(rng.uniform(-1.8, 1.8), expand=True, fillcolor=(236, 236, 232))
    elif split == "photo":
        r, g, b = img.split()
        r = r.point(lambda x: int(x * 0.86))
        g = g.point(lambda x: int(x * 0.83))
        b = b.point(lambda x: int(x * 0.78))
        img = Image.merge("RGB", (r, g, b)).rotate(rng.uniform(-2.5, 2.5), expand=True, fillcolor=(185, 178, 168))
        if photo_mode == "low_resolution":
            img = img.resize((640, 480), Image.Resampling.BILINEAR)
        elif photo_mode == "glare":
            draw = ImageDraw.Draw(img)
            w, h = img.size
            draw.ellipse((int(w * 0.30), int(h * 0.25), int(w * 0.65), int(h * 0.50)), fill=(255, 255, 255))

    img.save(out_png)


def _build_ground_truth_and_fixture_readings(
    spec: ScenarioSpec,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    clauses = dict(_contract_clauses_arabic(spec))
    promise_gt = {fact_name: dict(spec.promise_facts[fact_name]) for fact_name in FACT_NAMES}
    contract_gt: dict[str, Any] = {}
    read_a: dict[str, Any] = {}
    read_b: dict[str, Any] = {}

    for fact_name in FACT_NAMES:
        entry = spec.contract_facts[fact_name]
        status = entry["status"]
        value = entry["value"]
        unit = entry["unit"]
        ar_quote = clauses.get(fact_name, "")

        # Ground truth always stores the true readable document fact.
        contract_gt[fact_name] = {"status": status, "value": value, "unit": unit}

        if spec.simulate_pay_disagreement and fact_name == "basic_pay":
            read_a[fact_name] = {
                "status": "read",
                "value": _to_ar_digits(value),
                "unit": unit,
                "source_text": ar_quote,
                "page": 1,
            }
            read_b[fact_name] = {
                "status": "read",
                "value": value + 300,
                "unit": unit,
                "source_text": ar_quote.replace(_to_ar_digits(value), str(value + 300)),
                "page": 1,
            }
            continue

        if spec.simulate_unquoted_hallucination and fact_name == "allowances":
            read_a[fact_name] = {
                "status": "read",
                "value": 300,
                "unit": f"{spec.currency}/month",
                "source_text": "",
                "page": 1,
            }
            read_b[fact_name] = {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None}
            continue

        if spec.render_header_job_title and fact_name == "job_title":
            read_a[fact_name] = {
                "status": "read",
                "value": "AC Technician",
                "unit": None,
                "source_text": "نموذج عقد عمل موحد - فني تكييف",
                "page": 1,
                "from_header": True,
            }
            read_b[fact_name] = {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None}
            continue

        if status == "read":
            val_a = _to_ar_digits(value) if isinstance(value, (int, float)) else value
            cond = fact_name == "deductions_permitted" and value == "conditional"
            quote_text = ar_quote

            read_a[fact_name] = {
                "status": "read",
                "value": True if cond else val_a,
                "unit": unit,
                "source_text": quote_text,
                "page": 1,
                "conditional_only": cond,
            }
            read_b[fact_name] = {
                "status": "read",
                "value": True if cond else value,
                "unit": unit,
                "source_text": quote_text,
                "page": 1,
                "conditional_only": cond,
            }
        else:
            read_a[fact_name] = {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None}
            read_b[fact_name] = {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None}

    return promise_gt, contract_gt, read_a, read_b


def generate_testset(count: int = 24, out_dir: Path = CASES_DIR) -> list[Path]:
    """Create `count` invented Arabic-only cases evenly split across clean_page, scan, and photo."""
    rng = random.Random(20261220)
    out_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    splits = ("clean_page", "scan", "photo")

    for idx in range(1, count + 1):
        case_id = f"case_{idx:03d}"
        case_dir = out_dir / case_id
        case_dir.mkdir(parents=True, exist_ok=True)

        split = splits[(idx - 1) % 3]
        spec = _build_scenario(idx)

        promise_path = case_dir / "promise.png"
        _render_promise_png(promise_path, spec, case_id)

        pdf_path = case_dir / "contract.pdf"
        _render_arabic_contract_pdf(pdf_path, spec, case_id)

        photo_mode = "normal"
        expected_retake = False
        contract_input_name = "contract.pdf"

        if split in {"scan", "photo"}:
            if split == "photo":
                photo_cycle = (idx // 3) % 4
                if photo_cycle == 0:
                    photo_mode = "low_resolution"
                    expected_retake = True
                elif photo_cycle == 1:
                    photo_mode = "glare"
                    expected_retake = True
            png_contract = case_dir / "contract.png"
            _apply_scan_or_photo_degradation(pdf_path, png_contract, split=split, photo_mode=photo_mode, rng=rng)
            pdf_path.unlink()
            contract_input_name = "contract.png"
        else:
            # Remove stale contract.png if regenerating clean_page over old files.
            stale_png = case_dir / "contract.png"
            if stale_png.exists():
                stale_png.unlink()

        promise_gt, contract_gt, read_a, read_b = _build_ground_truth_and_fixture_readings(spec)
        metadata = {
            "case_id": case_id,
            "invented": True,
            "split": split,
            "photo_mode": photo_mode,
            "expected_needs_retake": expected_retake,
            "template_source": spec.template,
            "trap_type": spec.trap_type,
            "contract_file": contract_input_name,
            "promise_file": "promise.png",
        }
        (case_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        (case_dir / "ground_truth.json").write_text(
            json.dumps({"invented": True, "promise": promise_gt, "contract": contract_gt}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (case_dir / "model_readings.json").write_text(
            json.dumps(
                {"invented": True, "fixture_only": True, "reading_a": read_a, "reading_b": read_b},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        created.append(case_dir)

    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate invented Arabic-only SameDeal testset fixtures.")
    parser.add_argument("--count", type=int, default=24, help="Number of cases to generate (default: 24).")
    args = parser.parse_args(argv)
    created = generate_testset(count=args.count)
    print(f"Generated {len(created)} invented cases in {CASES_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
