"""Generate 24 invented WhatsApp/screenshot/poster promise cases paired with testset/cases/."""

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
from testset.generator import CASES_DIR

PROMISES_DIR = Path(__file__).resolve().parent / "promises"


@dataclass(frozen=True)
class PromiseScenario:
    case_index: int
    split: str  # "text" | "screenshot" | "poster"
    expected_comparison: str  # "worse" | "same" | "better"
    pattern_tag: str
    currency: str
    lines: list[str]
    facts: dict[str, dict[str, Any]]
    quotes: dict[str, str]
    simulate_disagreement: bool = False


def _empty_facts() -> dict[str, dict[str, Any]]:
    return {name: {"status": "not_stated", "value": None, "unit": None} for name in FACT_NAMES}


def _build_promise_scenario(index: int, contract_gt: dict[str, Any], currency: str) -> PromiseScenario:
    splits = ("text", "screenshot", "poster")
    split = splits[(index - 1) % 3]
    facts = _empty_facts()
    quotes: dict[str, str] = {}
    variant = index % 8

    # Base honest facts aligned with the paired contract.
    def _set(name: str, val: Any, unit: str | None, quote: str) -> None:
        facts[name] = {"status": "read", "value": val, "unit": unit}
        quotes[name] = quote

    if variant == 1:
        # Contract is WORSE (cut pay to 1200, keeps passport, worker pays fees).
        # Promise uses Hinglish/Devanagari/1.5k + INR beside Gulf + vague company claim + chat noise.
        expected = "worse"
        pattern = "hinglish_devanagari_inr_and_chat_noise"
        if index == 1:
            pay_line = f"Basic salary: dedh hazaar {currency}/month (Rs 35,000)"
            pay_val: Any = 1500
        elif index == 9:
            pay_line = f"Basic salary: १५०० {currency}/month (₹36,000)"
            pay_val = 1500
        else:
            pay_line = f"Basic salary: 1.5k {currency}/month (INR 35,500)"
            pay_val = 1500
        _set("job_title", "AC Technician", None, "Urgent requirement: AC Technician ✈️")
        _set("basic_pay", pay_val, f"{currency}/month", pay_line)
        _set("allowances", "free housing", None, "free food & stay provided ✅")
        _set("daily_hours", 8, "hours/day", "duty 8 hr, overtime extra 💰")
        _set("days_off", 1, "days/week", "1 day off per week (Friday)")
        _set("contract_length_months", 24, "months", "Contract: 24 months")
        _set("recruitment_fees_paid_by", "employer", None, "No agent fee, company pays visa")
        _set("passport_kept_by_employer", False, None, "Worker keeps passport always")
        lines = [
            "[12/14/26, 9:42 PM] +91 90000 00001: Forwarded",
            f"Salam bhai, best company hai (INVENTED CASE #{index:03d})",
            "Urgent requirement: AC Technician ✈️",
            pay_line,
            "free food & stay provided ✅",
            "duty 8 hr, overtime extra 💰",
            "1 day off per week (Friday)",
            "Contract: 24 months",
            "No agent fee, company pays visa",
            "Worker keeps passport always",
        ]
    elif variant == 2:
        # Contract is WORSE (12h/day, 0 days off, 180d probation). Promise uses duty 8 hr + overtime extra + range.
        expected = "worse"
        pattern = "range_duty_8_hr_overtime_extra"
        _set("job_title", "AC Technician", None, "Post: AC Technician")
        _set("basic_pay", "1800-2000", f"{currency}/month", f"Salary {1800}-{2000} {currency}/month")
        _set("daily_hours", 8, "hours/day", "duty 8 hr, overtime extra")
        _set("days_off", 1, "days/week", "Weekly rest: 1 day off per week")
        _set("probation_days", 90, "days", "Probation 90 days")
        _set("contract_length_months", 24, "months", "Duration 24 months")
        lines = [
            f"Invented Agent Offer #{index:03d} — Gulf Vacancy",
            "Post: AC Technician",
            f"Salary {1800}-{2000} {currency}/month",
            "duty 8 hr, overtime extra",
            "Weekly rest: 1 day off per week",
            "Probation 90 days",
            "Duration 24 months",
        ]
    elif variant == 3:
        # Contract is BETTER (contract pays 1800, employer pays fees; promise had fees 80,000 lagega + 1500 salary).
        expected = "better"
        pattern = "worker_fee_80000_lagega_and_approx"
        _set("job_title", "AC Technician", None, "Kaam: AC Technician")
        _set("basic_pay", "approx 1500", f"{currency}/month", f"Pay approx 1500 {currency}/month")
        _set("daily_hours", 10, "hours/day", "Duty 10 hr daily")
        _set("days_off", 1, "days/week", "1 day off per week")
        _set("recruitment_fees_paid_by", "worker", None, "fees 80,000 lagega worker ko")
        lines = [
            f"Bhai new Gulf job (INVENTED #{index:03d}) 👍",
            "Kaam: AC Technician",
            f"Pay approx 1500 {currency}/month",
            "Duty 10 hr daily",
            "1 day off per week",
            "fees 80,000 lagega worker ko",
        ]
    elif variant == 4:
        # Contract is BETTER on allowances/vague claims: promise says only "good salary, best company" -> not_stated!
        expected = "better"
        pattern = "vague_claims_not_stated"
        _set("basic_pay", 1600, f"{currency}/month", f"Basic {1600} {currency}/month")
        _set("daily_hours", 8, "hours/day", "8 hours per day")
        _set("days_off", 1, "days/week", "1 day off per week")
        # job_title & allowances are intentionally vague ("best company", "good allowances") -> not_stated!
        lines = [
            f"Best company hiring now! (INVENTED #{index:03d})",
            "Good allowances and great growth",
            f"Basic {1600} {currency}/month",
            "8 hours per day",
            "1 day off per week",
        ]
    elif variant == 5:
        # Disagreement check on promise (small blurred Devanagari/Hinglish amount) -> cannot_verify vs contract.
        expected = "same"
        pattern = "dual_reading_disagreement"
        _set("job_title", "AC Technician", None, "Role: AC Technician")
        _set("basic_pay", 1800, f"{currency}/month", f"Basic pay: १८०० {currency}/month")
        _set("daily_hours", 8, "hours/day", "Duty 8 hr")
        _set("days_off", 1, "days/week", "1 day off per week")
        return PromiseScenario(
            case_index=index,
            split=split,
            expected_comparison=expected,
            pattern_tag=pattern,
            currency=currency,
            lines=lines_for_v5(index, currency),
            facts=facts,
            quotes=quotes,
            simulate_disagreement=True,
        )
    elif variant == 6:
        # Contract is WORSE (general deductions permitted, 48 months contract).
        expected = "worse"
        pattern = "inr_beside_gulf_and_no_deductions"
        _set("job_title", "AC Technician", None, "Job: AC Technician")
        _set("basic_pay", 1800, f"{currency}/month", f"Salary 1800 {currency}/month (Rs 44,000)")
        _set("allowances", 400, f"{currency}/month", f"Allowance 400 {currency}/month")
        _set("total_pay", 2200, f"{currency}/month", f"Total 2200 {currency}/month")
        _set("daily_hours", 8, "hours/day", "Duty 8 hr")
        _set("days_off", 1, "days/week", "1 day off per week")
        _set("contract_length_months", 24, "months", "24 months contract")
        _set("deductions_permitted", False, None, "No salary deductions")
        lines = [
            f"Gulf AC Technician Poster (INVENTED #{index:03d})",
            "Job: AC Technician",
            f"Salary 1800 {currency}/month (Rs 44,000)",
            f"Allowance 400 {currency}/month",
            f"Total 2200 {currency}/month",
            "Duty 8 hr",
            "1 day off per week",
            "24 months contract",
            "No salary deductions",
        ]
    elif variant == 7:
        # Contract is SAME (48h/week & 6 working days vs 8h/day & 1 day off).
        expected = "same"
        pattern = "schedule_match_with_chat_noise"
        _set("job_title", "AC Technician", None, "Position: AC Technician 🔧")
        _set("basic_pay", 1800, f"{currency}/month", f"Basic 1800 {currency}/month")
        _set("allowances", 400, f"{currency}/month", f"Allowance 400 {currency}/month")
        _set("total_pay", 2200, f"{currency}/month", f"Total 2200 {currency}/month")
        _set("daily_hours", 8, "hours/day", "Duty 8 hr daily")
        _set("days_off", 1, "days/week", "1 day off per week")
        _set("contract_length_months", 24, "months", "24 months")
        _set("probation_days", 90, "days", "90 days probation")
        _set("recruitment_fees_paid_by", "employer", None, "Company pays all fees")
        _set("passport_kept_by_employer", False, None, "Passport stays with worker")
        _set("deductions_permitted", False, None, "No deductions")
        lines = [
            "Forwarded many times",
            f"[10:15 AM] Agent: Offer details (INVENTED #{index:03d})",
            "Position: AC Technician 🔧",
            f"Basic 1800 {currency}/month",
            f"Allowance 400 {currency}/month",
            f"Total 2200 {currency}/month",
            "Duty 8 hr daily",
            "1 day off per week",
            "24 months | 90 days probation",
            "Company pays all fees | Passport stays with worker | No deductions",
        ]
    else:
        # Variant 0: Clean SAME match.
        expected = "same"
        pattern = "honest_match_full_terms"
        _set("job_title", "AC Technician", None, "Job Title: AC Technician")
        _set("basic_pay", 1800, f"{currency}/month", f"Basic Pay: 1800 {currency}/month")
        _set("allowances", 400, f"{currency}/month", f"Allowances: 400 {currency}/month")
        _set("total_pay", 2200, f"{currency}/month", f"Total Pay: 2200 {currency}/month")
        _set("daily_hours", 8, "hours/day", "Working Hours: 8 hours per day")
        _set("days_off", 1, "days/week", "Days Off: 1 day off per week")
        _set("contract_length_months", 24, "months", "Contract Length: 24 months")
        _set("probation_days", 90, "days", "Probation: 90 days")
        _set("recruitment_fees_paid_by", "employer", None, "Recruitment Fees: Paid by employer")
        _set("passport_kept_by_employer", False, None, "Passport: Worker keeps passport")
        _set("deductions_permitted", False, None, "Deductions: Not permitted")
        lines = [f"Official Offer Summary (INVENTED #{index:03d})"] + [quotes[k] for k in FACT_NAMES if k in quotes]

    return PromiseScenario(
        case_index=index,
        split=split,
        expected_comparison=expected,
        pattern_tag=pattern,
        currency=currency,
        lines=lines,
        facts=facts,
        quotes=quotes,
    )


def lines_for_v5(index: int, currency: str) -> list[str]:
    return [
        f"WhatsApp Agent Offer (INVENTED #{index:03d})",
        "Role: AC Technician",
        f"Basic pay: १८०० {currency}/month",
        "Duty 8 hr",
        "1 day off per week",
    ]


def _render_screenshot_png(path: Path, lines: list[str], degrade_mode: str, rng: random.Random) -> None:
    bubbles = "".join(
        f"<div style='background:#dcf8c6;border-radius:10px;padding:8px 12px;margin:8px 0;"
        f"border:1px solid #c5e1a5;font-size:11pt'>{line}</div>"
        for line in lines
    )
    html = (
        "<div style='font-family:sans-serif;background:#e5ddd5;padding:16px'>"
        "<div style='background:#075e54;color:#fff;padding:10px;font-weight:bold;border-radius:6px'>"
        "WhatsApp Chat — INVENTED TEST FIXTURE</div>"
        f"{bubbles}</div>"
    )
    doc = pymupdf.open()
    page = doc.new_page(width=480, height=720)
    page.insert_htmlbox((16, 16, 464, 704), html)
    pix = page.get_pixmap(dpi=160, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    doc.close()

    if degrade_mode == "low_resolution":
        img = img.resize((600, 800), Image.Resampling.BILINEAR)
    elif degrade_mode == "glare":
        img = img.rotate(rng.uniform(-1.5, 1.5), expand=True, fillcolor=(180, 175, 165))
        r, g, b = img.split()
        img = Image.merge("RGB", (r.point(lambda x: int(x * 0.85)), g.point(lambda x: int(x * 0.85)), b.point(lambda x: int(x * 0.80))))
        draw = ImageDraw.Draw(img)
        w, h = img.size
        draw.ellipse((int(w * 0.25), int(h * 0.30), int(w * 0.65), int(h * 0.55)), fill=(255, 255, 255))
    img.save(path)


def _render_poster_png(path: Path, lines: list[str], degrade_mode: str, rng: random.Random) -> None:
    items = "".join(f"<li style='margin:8px 0;font-size:12pt'>{line}</li>" for line in lines[1:])
    html = (
        "<div style='font-family:sans-serif;border:4px solid #1b365d;padding:18px;background:#fff8e7'>"
        f"<h2 style='background:#1b365d;color:#fff;padding:12px;text-align:center;margin:0 0 12px 0'>{lines[0]}</h2>"
        f"<ul>{items}</ul>"
        "<p style='font-size:9pt;color:#555;text-align:center'>INVENTED JOB POSTER FOR TESTING ONLY</p>"
        "</div>"
    )
    doc = pymupdf.open()
    page = doc.new_page(width=520, height=740)
    page.insert_htmlbox((16, 16, 504, 724), html)
    pix = page.get_pixmap(dpi=160, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    doc.close()

    if degrade_mode == "glare":
        r, g, b = img.split()
        img = Image.merge("RGB", (r.point(lambda x: int(x * 0.86)), g.point(lambda x: int(x * 0.84)), b.point(lambda x: int(x * 0.78))))
        draw = ImageDraw.Draw(img)
        w, h = img.size
        draw.ellipse((int(w * 0.30), int(h * 0.25), int(w * 0.70), int(h * 0.52)), fill=(255, 255, 255))
    elif degrade_mode == "low_resolution":
        img = img.resize((620, 820), Image.Resampling.BILINEAR)
    img.save(path)


def _build_fixture_readings(spec: PromiseScenario) -> tuple[dict[str, Any], dict[str, Any]]:
    read_a: dict[str, Any] = {}
    read_b: dict[str, Any] = {}

    for fact_name in FACT_NAMES:
        gt_entry = spec.facts[fact_name]
        status = gt_entry["status"]
        value = gt_entry["value"]
        unit = gt_entry["unit"]
        quote = spec.quotes.get(fact_name)

        if spec.simulate_disagreement and fact_name == "basic_pay":
            read_a[fact_name] = {
                "status": "read",
                "value": "१८००",
                "unit": unit,
                "source_text": quote,
                "page": 1,
            }
            read_b[fact_name] = {
                "status": "read",
                "value": 1500,
                "unit": unit,
                "source_text": quote,
                "page": 1,
            }
            continue

        if status == "read":
            read_a[fact_name] = {
                "status": "read",
                "value": value,
                "unit": unit,
                "source_text": quote,
                "page": 1,
            }
            read_b[fact_name] = {
                "status": "read",
                "value": value,
                "unit": unit,
                "source_text": quote,
                "page": 1,
            }
        else:
            read_a[fact_name] = {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None}
            read_b[fact_name] = {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None}

    return read_a, read_b


def generate_promise_testset(
    cases_dir: Path = CASES_DIR,
    out_dir: Path = PROMISES_DIR,
    count: int = 24,
) -> list[Path]:
    """Create `count` invented promise cases paired 1-to-1 with contract cases in testset/cases/."""
    rng = random.Random(20261221)
    out_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []

    for idx in range(1, count + 1):
        case_id = f"case_{idx:03d}"
        promise_id = f"promise_{idx:03d}"
        contract_dir = cases_dir / case_id
        contract_meta = json.loads((contract_dir / "metadata.json").read_text(encoding="utf-8"))
        contract_gt = json.loads((contract_dir / "ground_truth.json").read_text(encoding="utf-8"))["contract"]
        currency = "SAR" if contract_meta["template_source"] == "saudi_estigdam" else "AED"

        spec = _build_promise_scenario(idx, contract_gt, currency)
        p_dir = out_dir / promise_id
        p_dir.mkdir(parents=True, exist_ok=True)

        degrade_mode = "normal"
        expected_retake = False
        if spec.split == "screenshot" and idx == 2:
            degrade_mode = "low_resolution"
            expected_retake = True
        elif spec.split == "poster" and idx == 6:
            degrade_mode = "glare"
            expected_retake = True

        if spec.split == "text":
            input_file = "promise.txt"
            (p_dir / input_file).write_text("\n".join(spec.lines) + "\n", encoding="utf-8")
            stale_png = p_dir / "promise.png"
            if stale_png.exists():
                stale_png.unlink()
        elif spec.split == "screenshot":
            input_file = "promise.png"
            _render_screenshot_png(p_dir / input_file, spec.lines, degrade_mode, rng)
            stale_txt = p_dir / "promise.txt"
            if stale_txt.exists():
                stale_txt.unlink()
        else:
            input_file = "promise.png"
            _render_poster_png(p_dir / input_file, spec.lines, degrade_mode, rng)
            stale_txt = p_dir / "promise.txt"
            if stale_txt.exists():
                stale_txt.unlink()

        read_a, read_b = _build_fixture_readings(spec)
        metadata = {
            "promise_id": promise_id,
            "paired_contract_case": case_id,
            "invented": True,
            "split": spec.split,
            "expected_comparison": spec.expected_comparison,
            "pattern_tag": spec.pattern_tag,
            "degrade_mode": degrade_mode,
            "expected_needs_retake": expected_retake,
            "promise_file": input_file,
        }
        (p_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        (p_dir / "ground_truth.json").write_text(
            json.dumps({"invented": True, "facts": spec.facts}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (p_dir / "model_readings.json").write_text(
            json.dumps(
                {"invented": True, "fixture_only": True, "reading_a": read_a, "reading_b": read_b},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        created.append(p_dir)

    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate 24 invented SameDeal promise test cases.")
    parser.add_argument("--count", type=int, default=24, help="Number of promise cases (default: 24).")
    args = parser.parse_args(argv)
    created = generate_promise_testset(count=args.count)
    print(f"Generated {len(created)} invented promise cases in {PROMISES_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
