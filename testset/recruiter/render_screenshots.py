"""Render invented WhatsApp screenshot fixtures for testset/recruiter/promise_cases.json."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
import pymupdf

SCREENSHOTS_DIR = Path(__file__).resolve().parent / "screenshots"

_CASES: list[tuple[str, str, list[str]]] = [
    (
        "rp02_hindi_free_visa.png",
        "hi",
        [
            "नमस्ते भाई — INVENTED TEST FIXTURE (RP02)",
            "सऊदी अरब के लिए AC Technician की भर्ती है।",
            "फ्री वीज़ा, कोई फीस नहीं है",
            "वेतन: 1800 SAR/month, ड्यूटी 8 घंटे रोज़",
        ],
    ),
    (
        "rp09_trap_en_medical_ticket.png",
        "en",
        [
            "Gulf Job Update — INVENTED TEST FIXTURE (RP09)",
            "Role: Electrician (Saudi Arabia)",
            "Salary: 1600 SAR/month, 8 hours/day",
            "Free visa! Only pay INR 15,000 for medical and air ticket",
        ],
    ),
    (
        "rp10_trap_hinglish_khud.png",
        "hi",
        [
            "New Vacancy — INVENTED TEST FIXTURE (RP10)",
            "Kaam: Plumber (UAE), salary 1500 AED/month",
            "Free visa bhai, lekin medical aur ticket ka khud dena padega (Rs 18,000)",
        ],
    ),
    (
        "rp11_trap_hindi_unpriced.png",
        "hi",
        [
            "नई भर्ती — INVENTED TEST FIXTURE (RP11)",
            "काम: ड्राइवर (कतर), सैलरी 1700 QAR/month",
            "फ्री वीज़ा! पर मेडिकल और टिकट के लिए अलग से खर्च देना होगा",
        ],
    ),
    (
        "rp12_en_free_visa_zero.png",
        "en",
        [
            "Direct Hiring — INVENTED TEST FIXTURE (RP12)",
            "Agency: INVENTED BrightPath Overseas",
            "Free visa offer — INR 0 processing fee",
            "Duty 8 hours/day, 1 day off per week",
        ],
    ),
]


def _render_whatsapp_png(path: Path, lines: list[str]) -> None:
    bubbles = "".join(
        '<div style="background:#ffffff;border:1px solid #d1d7db;border-radius:8px;padding:10px 12px;margin:10px 0;'
        'font-size:12pt;line-height:1.45;color:#111b21">'
        f'{line}<div style="text-align:right;font-size:8pt;color:#667781;margin-top:4px">10:15 AM ✓✓</div></div>'
        for line in lines
    )
    html = (
        '<div style="font-family:sans-serif;background:#e5ddd5;padding:16px">'
        '<div style="background:#075e54;color:#fff;padding:10px 12px;font-weight:bold;border-radius:6px">'
        'WhatsApp Chat — INVENTED TEST FIXTURE</div>'
        f"{bubbles}</div>"
    )
    doc = pymupdf.open()
    page = doc.new_page(width=480, height=700)
    page.insert_htmlbox((16, 16, 464, 684), html)
    pix = page.get_pixmap(dpi=160, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    doc.close()
    img.save(path)


def main() -> None:
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    for filename, _lang, lines in _CASES:
        out = SCREENSHOTS_DIR / filename
        _render_whatsapp_png(out, lines)
        print(f"Wrote {out}")


if __name__ == "__main__":
    main()
