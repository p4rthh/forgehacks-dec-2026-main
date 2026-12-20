"""Generate the invented SameDeal demo case assets in testset/demo/.

Every worker name, employer, recruiting agent, license, and document in this
directory is INVENTED for offline rehearsal and demo testing only. No real
people, phone numbers, or passport details are used.

The contract photo is stamped onto the official public Saudi Estigdam template
(`testset/public_contracts/saudi_estigdam_unified.pdf`, listed in issue #6).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import random
from typing import Any

from PIL import Image, ImageDraw
import pymupdf

DEMO_DIR = Path(__file__).resolve().parent
PUBLIC_CONTRACT_PDF = (
    Path(__file__).resolve().parent.parent / "public_contracts" / "saudi_estigdam_unified.pdf"
)

INVENTED_WORKER = "INVENTED Demo Worker — Arjun Kumar (Fictional)"
INVENTED_EMPLOYER = "INVENTED Gulf Cool Maintenance LLC (Fictional)"
INVENTED_AGENT = "INVENTED Sunrise Gulf Manpower"
INVENTED_LICENSE = "B-0999/DEL/DEMO/2026"

# Shared verbatim lines shown on the contract photo (Arabic with English).
CONTRACT_CLAUSE_LINES: list[tuple[str, str]] = [
    ("job_title", "الوظيفة: فني تكييف / Job title: Air Conditioning Technician"),
    ("basic_pay", "الراتب الأساسي: ١٦٠٠ ريال سعودي شهرياً / Basic salary: 1600 SAR/month"),
    ("allowances", "بدل السكن: ٦٠٠ ريال سعودي شهرياً / Housing allowance: 600 SAR/month"),
    ("total_pay", "إجمالي الأجر الشهري: ٢٢٠٠ ريال سعودي شهرياً / Total monthly pay: 2200 SAR/month"),
    ("daily_hours", "ساعات العمل اليومية: ٨ ساعات يومياً / Daily hours: 8 hours/day"),
    ("days_off", "الراحة الأسبوعية: ١ يوم إجازة أسبوعياً / Weekly rest: 1 day off per week"),
    ("contract_length_months", "مدة العقد: ٢٤ شهراً / Contract length: 24 months"),
    ("probation_days", "فترة التجربة: ٩٠ يوماً / Probation period: 90 days"),
    (
        "recruitment_fees_paid_by",
        "رسوم الاستقدام: يتحمل الطرف الثاني (العامل) رسوم الاستقدام / Second Party (Worker) pays recruitment fees",
    ),
    (
        "recruitment_fee_amount",
        "مبلغ رسوم الاستقدام: ٦٥,٠٠٠ روبية هندية / Recruitment fee: INR 65,000",
    ),
    (
        "passport_kept_by_employer",
        "جواز السفر: يحتفظ العامل بجواز سفره ولا يجوز حجزه / Worker keeps passport; employer does not keep passport",
    ),
    (
        "deductions_permitted",
        "الخصومات: لا يجوز خصم أي مبالغ من أجر العامل / Deductions are not permitted",
    ),
    (
        "recruiting_agent_name",
        f"مكتب التوظيف: {INVENTED_AGENT} / Recruiting agent: {INVENTED_AGENT}",
    ),
    (
        "recruiting_agent_license",
        f"رقم الترخيص: {INVENTED_LICENSE} / Agent licence: {INVENTED_LICENSE}",
    ),
]

# Shared verbatim bubbles on the Hindi/Hinglish WhatsApp promise screenshot.
HINGLISH_PROMISE_LINES: list[tuple[str, str]] = [
    ("intro", "नमस्ते भाई — Saudi Arabia (Riyadh) ke liye urgent vacancy! [INVENTED DEMO DATA]"),
    ("job_title", "काम / Role: AC Technician (फ्री रहना, बढ़िया कंपनी)"),
    ("basic_pay", "बेसिक सैलरी: 2200 SAR/month"),
    ("allowances", "रहना: मुफ्त रहना (free housing)"),
    ("daily_hours", "ड्यूटी: 8 घंटे रोज़ (8 hours/day)"),
    ("days_off", "साप्ताहिक छुट्टी: 1 day off per week"),
    ("contract_length_months", "Contract period: 24 months"),
    ("probation_days", "Probation: 90 days"),
    ("fees", "फ्री वीज़ा, कोई फीस नहीं (free visa, no fees)"),
    ("passport_kept_by_employer", "Passport aapke paas rahega (worker keeps passport)"),
    ("deductions_permitted", "Salary se koi katauti nahi (deductions prohibited)"),
    ("recruiting_agent_name", f"Agency: {INVENTED_AGENT}"),
]

# Backup English-only WhatsApp promise screenshot.
ENGLISH_PROMISE_LINES: list[tuple[str, str]] = [
    ("intro", "Hello! Urgent opening in Riyadh, Saudi Arabia. [INVENTED DEMO DATA]"),
    ("job_title", "Role: AC Technician"),
    ("basic_pay", "Basic salary: 2200 SAR/month"),
    ("allowances", "Allowances: Free housing included"),
    ("daily_hours", "Duty: 8 hours/day"),
    ("days_off", "Weekly rest: 1 day off per week"),
    ("contract_length_months", "Contract length: 24 months"),
    ("probation_days", "Probation period: 90 days"),
    ("fees", "Free visa — no fees for the worker"),
    ("passport_kept_by_employer", "Worker keeps passport"),
    ("deductions_permitted", "Deductions are not permitted"),
    ("recruiting_agent_name", f"Recruiting agency: {INVENTED_AGENT}"),
]


def _render_whatsapp_png(path: Path, header_subtitle: str, lines: list[tuple[str, str]]) -> None:
    """Render a realistic invented WhatsApp screenshot with crisp Devanagari & Latin text."""
    bubbles = []
    for idx, (_key, text) in enumerate(lines):
        minute = 10 + idx
        bubbles.append(
            '<div style="background:#ffffff;border:1px solid #d1d7db;border-radius:10px;'
            'padding:8px 12px;margin:7px 0;font-size:11pt;line-height:1.4;color:#111b21">'
            f"{text}"
            f'<div style="text-align:right;font-size:7.5pt;color:#667781;margin-top:2px">10:{minute:02d} AM ✓✓</div>'
            "</div>"
        )
    html = (
        '<div style="font-family:sans-serif;background:#e5ddd5;padding:12px;border-radius:8px">'
        '<div style="background:#075e54;color:#ffffff;padding:10px 14px;border-radius:6px;margin-bottom:8px">'
        f'<div style="font-size:12pt;font-weight:bold">{INVENTED_AGENT} (INVENTED)</div>'
        f'<div style="font-size:8.5pt;color:#d9fdd3">{header_subtitle} · online</div>'
        "</div>"
        + "".join(bubbles)
        + '<div style="margin-top:8px;padding:6px 10px;background:#fef3c7;border:1px solid #d97706;'
        'border-radius:6px;font-size:8pt;color:#78350f">'
        "INVENTED DEMO DATA — fictional worker &amp; recruiter. No real names or numbers."
        "</div>"
        "</div>"
    )
    doc = pymupdf.open()
    page = doc.new_page(width=540, height=790)
    page.insert_htmlbox((12, 12, 528, 778), html)
    pix = page.get_pixmap(dpi=200, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    doc.close()
    img.save(path, format="PNG")


def _render_contract_pages() -> tuple[Image.Image, Image.Image]:
    """Stamp bilingual Arabic+English clauses onto the public Saudi Estigdam template."""
    if not PUBLIC_CONTRACT_PDF.exists():
        raise FileNotFoundError(f"Missing public template PDF: {PUBLIC_CONTRACT_PDF}")

    clause_divs = []
    for _key, line in CONTRACT_CLAUSE_LINES:
        if " / " in line:
            ar_part, en_part = line.split(" / ", 1)
            clause_divs.append(
                '<div style="border:1px solid #cbd5e1;background:#ffffff;'
                'padding:4px 8px;margin:3px 0;font-size:8.6pt;line-height:1.28;color:#111827">'
                f'<div dir="rtl" style="text-align:right;font-weight:bold;color:#0f172a">{ar_part}</div>'
                f'<div dir="ltr" style="text-align:left;color:#334155">{en_part}</div>'
                "</div>"
            )
        else:
            clause_divs.append(
                '<div dir="rtl" style="border:1px solid #cbd5e1;background:#ffffff;'
                'padding:5px 8px;margin:3px 0;font-size:8.8pt;line-height:1.3;color:#111827">'
                f"{line}</div>"
            )
    clauses_html = "".join(clause_divs)
    page1_html = (
        '<div style="font-family:sans-serif;background:#ffffff;border:2px solid #1e3a5f;'
        'padding:8px 10px;color:#111827">'
        '<div style="background:#fef3c7;border:1px solid #d97706;padding:3px 8px;margin-bottom:5px;'
        'font-size:7.8pt;text-align:center;color:#78350f">'
        "<b>INVENTED DEMO CONTRACT (وثيقة اختبار مختلقة)</b> — Based on public Saudi Estigdam template (#6). Not a real contract."
        "</div>"
        '<div dir="rtl" style="text-align:center;font-size:11.5pt;font-weight:bold;color:#1e3a5f;margin-bottom:2px">'
        "نموذج عقد العمل الموحد — Unified Employment Contract"
        "</div>"
        f'<div style="font-size:8pt;text-align:center;color:#334155;margin-bottom:5px">'
        f"Employer: {INVENTED_EMPLOYER} &nbsp;|&nbsp; Worker: {INVENTED_WORKER}"
        "</div>"
        f"{clauses_html}"
        "</div>"
    )
    page2_html = (
        '<div style="font-family:sans-serif;background:#ffffff;border:2px solid #1e3a5f;'
        'padding:14px 16px;color:#111827">'
        '<div style="background:#fef3c7;border:1px solid #d97706;padding:6px 10px;margin-bottom:14px;'
        'font-size:8.8pt;text-align:center;color:#78350f">'
        "<b>INVENTED DEMO CONTRACT — PAGE 2 OF 2</b>"
        "</div>"
        '<div dir="rtl" style="text-align:right;font-size:10.5pt;line-height:1.6;margin-bottom:8px;color:#0f172a">'
        "تم توقيع هذا العقد المختلق لأغراض العرض التجريبي فقط، ولا يمثل أي عامل أو صاحب عمل حقيقي."
        "</div>"
        '<div dir="ltr" style="text-align:left;font-size:9.8pt;line-height:1.5;margin-bottom:22px;color:#334155">'
        "Signed solely as an invented demo contract for offline rehearsal. No real worker, employer, or passport data."
        "</div>"
        '<div dir="ltr" style="border-top:1.5px dashed #64748b;padding-top:16px;font-size:9.8pt;line-height:1.9">'
        f"<b>First Party (Employer):</b> {INVENTED_EMPLOYER}<br/>"
        "Signature: __________________________ &nbsp;&nbsp; Date: 2026-12-20<br/><br/>"
        f"<b>Second Party (Worker):</b> {INVENTED_WORKER}<br/>"
        "Signature: __________________________ &nbsp;&nbsp; Date: 2026-12-20"
        "</div>"
        '<div dir="rtl" style="text-align:right;margin-top:18px;font-size:9.2pt;color:#475569">'
        "توقيع الطرف الأول والطرف الثاني — صفحة ٢ من ٢"
        "</div>"
        "</div>"
    )

    with pymupdf.open(PUBLIC_CONTRACT_PDF) as doc:
        p1 = doc[1]
        # Mask old blank form body beneath the real Saudi Estigdam header while keeping page footer.
        p1.draw_rect(pymupdf.Rect(24, 96, p1.rect.width - 24, p1.rect.height - 46), color=(1, 1, 1), fill=(1, 1, 1))
        p1.insert_htmlbox((28, 102, p1.rect.width - 28, p1.rect.height - 50), page1_html)
        pix1 = p1.get_pixmap(dpi=150, alpha=False)
        img1 = Image.frombytes("RGB", [pix1.width, pix1.height], pix1.samples)

        p2 = doc[5]
        # Mask old template instructions beneath the real header so page 2 is clean and unambiguous.
        p2.draw_rect(pymupdf.Rect(24, 74, p2.rect.width - 24, p2.rect.height - 48), color=(1, 1, 1), fill=(1, 1, 1))
        p2.insert_htmlbox((34, 150, p2.rect.width - 34, p2.rect.height - 90), page2_html)
        pix2 = p2.get_pixmap(dpi=150, alpha=False)
        img2 = Image.frombytes("RGB", [pix2.width, pix2.height], pix2.samples)

    return img1, img2


def _compose_spread(page_1: Image.Image, page_2: Image.Image, desk: tuple[int, int, int]) -> Image.Image:
    w1, h1 = page_1.size
    w2, h2 = page_2.size
    pad = 48
    gap = 32
    canvas = Image.new("RGB", (pad * 2 + w1 + gap + w2, pad * 2 + max(h1, h2)), desk)
    canvas.paste(page_1, (pad, pad))
    canvas.paste(page_2, (pad + w1 + gap, pad))
    return canvas


def _apply_soft_shadow(img: Image.Image) -> Image.Image:
    """Apply a realistic gentle diagonal desk shadow without tripping too_dark/glare checks."""
    w, h = img.size
    # Build a smooth diagonal shadow multiplier in [0.76, 0.96] with low-res resize for speed.
    gw, gh = 160, 120
    mask_l = Image.new("L", (gw, gh))
    px = mask_l.load()
    for y in range(gh):
        ny = y / max(1, gh - 1)
        for x in range(gw):
            nx = x / max(1, gw - 1)
            # Soft shadow sweeping across bottom-right corner like a phone/hand blocking overhead light.
            diag = 0.62 * nx + 0.58 * ny
            dip = max(0.0, diag - 0.35)
            shade = 0.96 - 0.21 * min(1.0, dip * 1.15)
            # Subtle warm vignette toward edges
            edge = math.hypot(nx - 0.5, ny - 0.5)
            shade *= 1.0 - 0.05 * max(0.0, edge - 0.35)
            px[x, y] = max(180, min(250, int(round(shade * 255))))
    mask = mask_l.resize((w, h), Image.Resampling.BILINEAR)

    # Mild warm tungsten tint for phone camera look.
    r, g, b = img.split()
    m_vals = mask.tobytes()
    out_channels = []
    for ch, tint in ((r, 1.00), (g, 0.985), (b, 0.955)):
        c_bytes = ch.tobytes()
        buf = bytearray(len(c_bytes))
        for i, (cv, mv) in enumerate(zip(c_bytes, m_vals)):
            val = int(cv * (mv / 255.0) * tint)
            buf[i] = 255 if val > 255 else val
        out_channels.append(Image.frombytes("L", (w, h), bytes(buf)))
    return Image.merge("RGB", tuple(out_channels))


def _save_contract_photos(clean_path: Path, photo_path: Path) -> None:
    page_1, page_2 = _render_contract_pages()
    desk = (196, 190, 181)
    spread = _compose_spread(page_1, page_2, desk=desk)

    # Backup clean photo: upright, even warm lighting, light JPEG compression.
    r, g, b = spread.split()
    clean = Image.merge(
        "RGB",
        (
            r.point(lambda v: int(v * 0.96)),
            g.point(lambda v: int(v * 0.95)),
            b.point(lambda v: int(v * 0.93)),
        ),
    )
    clean.save(clean_path, format="JPEG", quality=93)

    # Main realistic phone photo: slight tilt (~2.6 deg), soft hand/phone shadow, subtle JPEG artifacts.
    rng = random.Random(45)
    angle = rng.uniform(2.3, 2.9)
    shadowed = _apply_soft_shadow(spread)
    tilted = shadowed.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=desk)
    # Add tiny border label so anyone inspecting knows it is invented.
    draw = ImageDraw.Draw(tilted)
    draw.text((18, 14), "INVENTED DEMO PHOTO (Saudi Estigdam template, issue #6)", fill=(70, 62, 54))
    tilted.save(photo_path, format="JPEG", quality=84)


def _promise_raw(
    *,
    is_english: bool,
) -> dict[str, dict[str, Any]]:
    if is_english:
        return {
            "basic_pay": {"status": "read", "value": 2200, "unit": "SAR/month", "source_text": "Basic salary: 2200 SAR/month", "page": 1},
            "allowances": {"status": "read", "value": "free housing", "unit": None, "source_text": "Allowances: Free housing included", "page": 1},
            "total_pay": {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None},
            "daily_hours": {"status": "read", "value": 8, "unit": "hours/day", "source_text": "Duty: 8 hours/day", "page": 1},
            "days_off": {"status": "read", "value": 1, "unit": "days/week", "source_text": "Weekly rest: 1 day off per week", "page": 1},
            "job_title": {"status": "read", "value": "AC Technician", "unit": None, "source_text": "Role: AC Technician", "page": 1},
            "contract_length_months": {"status": "read", "value": 24, "unit": "months", "source_text": "Contract length: 24 months", "page": 1},
            "probation_days": {"status": "read", "value": 90, "unit": "days", "source_text": "Probation period: 90 days", "page": 1},
            "recruitment_fees_paid_by": {"status": "read", "value": "none", "unit": None, "source_text": "Free visa — no fees for the worker", "page": 1},
            "passport_kept_by_employer": {"status": "read", "value": False, "unit": None, "source_text": "Worker keeps passport", "page": 1},
            "deductions_permitted": {"status": "read", "value": False, "unit": None, "source_text": "Deductions are not permitted", "page": 1},
            "recruiting_agent_name": {"status": "read", "value": INVENTED_AGENT, "unit": None, "source_text": f"Recruiting agency: {INVENTED_AGENT}", "page": 1},
            "recruiting_agent_license": {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None},
            "recruitment_fee_amount": {"status": "read", "value": 0, "unit": None, "source_text": "Free visa — no fees for the worker", "page": 1},
        }
    return {
        "basic_pay": {"status": "read", "value": 2200, "unit": "SAR/month", "source_text": "बेसिक सैलरी: 2200 SAR/month", "page": 1},
        "allowances": {"status": "read", "value": "free housing", "unit": None, "source_text": "रहना: मुफ्त रहना (free housing)", "page": 1},
        "total_pay": {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None},
        "daily_hours": {"status": "read", "value": 8, "unit": "hours/day", "source_text": "ड्यूटी: 8 घंटे रोज़ (8 hours/day)", "page": 1},
        "days_off": {"status": "read", "value": 1, "unit": "days/week", "source_text": "साप्ताहिक छुट्टी: 1 day off per week", "page": 1},
        "job_title": {"status": "read", "value": "AC Technician", "unit": None, "source_text": "काम / Role: AC Technician", "page": 1},
        "contract_length_months": {"status": "read", "value": 24, "unit": "months", "source_text": "Contract period: 24 months", "page": 1},
        "probation_days": {"status": "read", "value": 90, "unit": "days", "source_text": "Probation: 90 days", "page": 1},
        "recruitment_fees_paid_by": {"status": "read", "value": "none", "unit": None, "source_text": "फ्री वीज़ा, कोई फीस नहीं (free visa, no fees)", "page": 1},
        "passport_kept_by_employer": {"status": "read", "value": False, "unit": None, "source_text": "Passport aapke paas rahega (worker keeps passport)", "page": 1},
        "deductions_permitted": {"status": "read", "value": False, "unit": None, "source_text": "Salary se koi katauti nahi (deductions prohibited)", "page": 1},
        "recruiting_agent_name": {"status": "read", "value": INVENTED_AGENT, "unit": None, "source_text": f"Agency: {INVENTED_AGENT}", "page": 1},
        "recruiting_agent_license": {"status": "not_stated", "value": None, "unit": None, "source_text": None, "page": None},
        "recruitment_fee_amount": {"status": "read", "value": 0, "unit": None, "source_text": "फ्री वीज़ा, कोई फीस नहीं (free visa, no fees)", "page": 1},
    }


def _contract_raw() -> dict[str, dict[str, Any]]:
    by_key = dict(CONTRACT_CLAUSE_LINES)
    return {
        "basic_pay": {"status": "read", "value": 1600, "unit": "SAR/month", "source_text": by_key["basic_pay"], "page": 1},
        "allowances": {"status": "read", "value": 600, "unit": "SAR/month", "source_text": by_key["allowances"], "page": 1},
        "total_pay": {"status": "read", "value": 2200, "unit": "SAR/month", "source_text": by_key["total_pay"], "page": 1},
        "daily_hours": {"status": "read", "value": 8, "unit": "hours/day", "source_text": by_key["daily_hours"], "page": 1},
        "days_off": {"status": "read", "value": 1, "unit": "days/week", "source_text": by_key["days_off"], "page": 1},
        "job_title": {"status": "read", "value": "Air Conditioning Technician", "unit": None, "source_text": by_key["job_title"], "page": 1},
        "contract_length_months": {"status": "read", "value": 24, "unit": "months", "source_text": by_key["contract_length_months"], "page": 1},
        "probation_days": {"status": "read", "value": 90, "unit": "days", "source_text": by_key["probation_days"], "page": 1},
        "recruitment_fees_paid_by": {"status": "read", "value": "worker", "unit": None, "source_text": by_key["recruitment_fees_paid_by"], "page": 1},
        "passport_kept_by_employer": {"status": "read", "value": False, "unit": None, "source_text": by_key["passport_kept_by_employer"], "page": 1},
        "deductions_permitted": {"status": "read", "value": False, "unit": None, "source_text": by_key["deductions_permitted"], "page": 1},
        "recruiting_agent_name": {"status": "read", "value": INVENTED_AGENT, "unit": None, "source_text": by_key["recruiting_agent_name"], "page": 1},
        "recruiting_agent_license": {"status": "read", "value": INVENTED_LICENSE, "unit": None, "source_text": by_key["recruiting_agent_license"], "page": 1},
        "recruitment_fee_amount": {"status": "read", "value": 65000, "unit": "INR", "source_text": by_key["recruitment_fee_amount"], "page": 1},
    }


def _strip_quote(fact_map: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        name: {"status": row["status"], "value": row["value"], "unit": row["unit"]}
        for name, row in fact_map.items()
    }


def build_expected_json() -> dict[str, Any]:
    return {
        "demo_id": "demo_ac_tech_riyadh",
        "invented": True,
        "notice": (
            "INVENTED DEMO DATA — fictional worker, employer, recruiting agent, license, and contract "
            "stamped onto the public Saudi Estigdam template (issue #6). No real names or numbers."
        ),
        "worker": INVENTED_WORKER,
        "employer": INVENTED_EMPLOYER,
        "template_source": "testset/public_contracts/saudi_estigdam_unified.pdf",
        "story": (
            "One worker, two documents, one big lie (basic pay cut from 2200 to 1600 SAR/month with "
            "600 SAR housing counted inside total_pay=2200 to hide it), plus a hidden 65,000 INR "
            "recruitment fee charged to the worker after promising 'free visa, no fees'."
        ),
        "variants": {
            "main": {
                "description": "Primary stage demo: Hindi/Hinglish WhatsApp screenshot + tilted/shadowed Arabic+English contract JPEG.",
                "promise_file": "promise_hinglish.png",
                "promise_lang": "hi",
                "contract_file": "contract_photo.jpg",
                "contract_lang": "ar",
                "expected_needs_retake": False,
            },
            "clean_photo": {
                "description": "Backup #1: same Hindi/Hinglish WhatsApp screenshot + upright, evenly lit Arabic+English contract JPEG.",
                "promise_file": "promise_hinglish.png",
                "promise_lang": "hi",
                "contract_file": "contract_clean.jpg",
                "contract_lang": "ar",
                "expected_needs_retake": False,
            },
            "english_promise": {
                "description": "Backup #2: English-only WhatsApp screenshot + main tilted/shadowed Arabic+English contract JPEG.",
                "promise_file": "promise_english.png",
                "promise_lang": "en",
                "contract_file": "contract_photo.jpg",
                "contract_lang": "ar",
                "expected_needs_retake": False,
            },
        },
        "promise_expected": _strip_quote(_promise_raw(is_english=False)),
        "contract_expected": _strip_quote(_contract_raw()),
        "compare_expected": {
            "basic_pay": "worse",
            "allowances": "changed_undetermined",
            "total_pay": "same",
            "daily_hours": "same",
            "days_off": "same",
            "job_title": "same",
            "contract_length_months": "same",
            "probation_days": "same",
            "recruitment_fees_paid_by": "worse",
            "passport_kept_by_employer": "same",
            "deductions_permitted": "same",
        },
        "recruiter_compare_expected": {
            "recruiting_agent_name": {"promise": INVENTED_AGENT, "contract": INVENTED_AGENT},
            "recruiting_agent_license": {"promise": None, "contract": INVENTED_LICENSE},
            "recruitment_fee_amount": {"promise": 0, "contract": 65000, "contract_unit": "INR"},
            "fee_comparison": {"status": "changed", "change_direction": "worse"},
        },
        "expected_warnings": {
            "basic_pay": "deception",
            "recruitment_fees_paid_by": "debt_bondage",
        },
        "expected_rule_flags": {
            "IN_RA_FEE_CAP": "differs_from_rule",
            "SA_MRW_2025": "differs_from_rule",
            "SA_RECRUITMENT_FEES": "differs_from_rule",
        },
    }


def build_model_readings_json() -> dict[str, Any]:
    hinglish_p = _promise_raw(is_english=False)
    english_p = _promise_raw(is_english=True)
    contract_c = _contract_raw()
    return {
        "invented": True,
        "fixture_only": True,
        "notice": "Deterministic offline fixtures for checking demo pipeline logic — NOT real model accuracy.",
        "variants": {
            "main": {
                "promise_reading_a": hinglish_p,
                "promise_reading_b": hinglish_p,
                "contract_reading_a": contract_c,
                "contract_reading_b": contract_c,
            },
            "clean_photo": {
                "promise_reading_a": hinglish_p,
                "promise_reading_b": hinglish_p,
                "contract_reading_a": contract_c,
                "contract_reading_b": contract_c,
            },
            "english_promise": {
                "promise_reading_a": english_p,
                "promise_reading_b": english_p,
                "contract_reading_a": contract_c,
                "contract_reading_b": contract_c,
            },
        },
    }


def main() -> None:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    _render_whatsapp_png(
        DEMO_DIR / "promise_hinglish.png",
        "WhatsApp Chat · Hindi/Hinglish",
        HINGLISH_PROMISE_LINES,
    )
    _render_whatsapp_png(
        DEMO_DIR / "promise_english.png",
        "WhatsApp Chat · English Backup",
        ENGLISH_PROMISE_LINES,
    )
    _save_contract_photos(
        DEMO_DIR / "contract_clean.jpg",
        DEMO_DIR / "contract_photo.jpg",
    )
    (DEMO_DIR / "expected.json").write_text(
        json.dumps(build_expected_json(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (DEMO_DIR / "model_readings.json").write_text(
        json.dumps(build_model_readings_json(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Generated invented demo case in {DEMO_DIR}")


if __name__ == "__main__":
    main()
