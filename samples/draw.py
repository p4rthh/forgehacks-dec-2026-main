"""Draw the sample papers, messages and table from data.json.

    python -m samples.draw

Every name in them is invented and every page says so. manifest.json records what was
drawn from what, so a change to the data without a new drawing fails the test.
"""

from __future__ import annotations

import hashlib
import html
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw
import pymupdf

SAMPLES = Path(__file__).resolve().parent
PAGE_WIDTH, PAGE_HEIGHT = 595, 842  # A4 in points
CHAT_WIDTH, CHAT_HEIGHT = 390, 780
LONG_PAGES = 10
CHAT_GROUND = (236 / 255, 229 / 255, 221 / 255)  # the wallpaper colour of a phone chat
# General conditions for the long contract. They state no term that is compared.
GENERAL_CONDITIONS = (
    ("Conduct", "The Employee follows the safety rules of the site and wears the clothing provided."),
    ("Equipment", "Tools and protective equipment are provided by the Employer and returned after use."),
    ("Records", "Attendance is recorded each day and may be seen by the Employee on request."),
    ("Safety training", "Training is given before work starts and again when the site changes."),
    ("Communication", "Notices are posted at the site office in English and Arabic."),
    ("Complaints", "A complaint may be raised with the site supervisor or the office in writing."),
    ("Confidentiality", "Drawings and client information are not shared outside the company."),
    ("Changes", "A change to this contract is made in writing and signed by both parties."),
    ("Notices", "Each party keeps the other informed of a change of address."),
)


def load() -> dict:
    return json.loads((SAMPLES / "data.json").read_text(encoding="utf-8"))


def _block(line: dict, number: int | None, rtl: bool) -> str:
    if "h" in line:
        return f"<h4>{html.escape(line['h'])}</h4>"
    text = html.escape(line["s"])
    label = f"{number}. " if number is not None else ""
    return f"<p style='margin:9px 0' dir='{'rtl' if rtl else 'ltr'}'>{label}{text}</p>"


def _page(
    document: pymupdf.Document, body: str, notice: str, footer: str, size=(PAGE_WIDTH, PAGE_HEIGHT), background=None,
) -> None:
    width, height = size
    page = document.new_page(width=width, height=height)
    if background:
        page.draw_rect(page.rect, color=None, fill=background)
    page.insert_htmlbox(
        (24, 14, width - 24, 52),
        f"<p style='font-family:sans-serif;font-size:9pt;text-align:center;color:#a00000'><b>{html.escape(notice)}</b></p>",
    )
    spare, _ = page.insert_htmlbox(
        (44, 62, width - 44, height - 46),
        f"<div style='font-family:sans-serif;font-size:11.5pt'>{body}</div>", scale_low=1,
    )
    if spare < 0:
        raise ValueError(f"the text does not fit on a page: {body[:60]}")
    if footer:
        page.insert_htmlbox(
            (44, height - 40, width - 44, height - 14),
            f"<p style='font-family:sans-serif;font-size:8pt;text-align:center'>{html.escape(footer)}</p>",
        )


def _heading(paper: dict) -> str:
    place = "dir='rtl'" if paper.get("language") == "ar" else ""
    return f"<h2 {place}>{html.escape(paper['title'])}</h2><p {place}>{html.escape(paper['from'])}</p><hr>"


def _signatures(paper: dict) -> str:
    if paper.get("language") == "ar":
        return (
            "<div dir='rtl'><br><p>توقيع الطرف الأول (صاحب العمل): ______________</p>"
            "<p>توقيع الطرف الثاني (العامل): ______________</p></div>"
        )
    if paper["style"] == "letter":
        return "<br><p>Signature: ______________</p><p>Signed by: the hiring office (invented)</p>"
    return (
        "<br><p>Signature of the Employer: ______________</p>"
        "<p>Signature of the Employee: ______________</p>"
    )


def document(paper: dict, notice: str) -> pymupdf.Document:
    """A letter or a contract as pages."""
    made = pymupdf.open()
    rtl = paper.get("language") == "ar"
    lines = paper["lines"]
    numbered = paper["style"] != "letter"

    def blocks(part: list[dict], start: int = 1) -> str:
        out, number = [], start
        for line in part:
            counted = numbered and "s" in line
            out.append(_block(line, number if counted else None, rtl))
            number += counted
        return "".join(out)

    if paper["style"] != "long":
        _page(made, _heading(paper) + blocks(lines) + _signatures(paper), notice, "Page 1 of 1")
        return made

    cut = next(index for index, line in enumerate(lines) if "last_page" in line)
    first, last = lines[:cut], lines[cut + 1:]
    _page(made, _heading(paper) + blocks(first), notice, f"Page 1 of {LONG_PAGES}")
    for number, (title, text) in enumerate(GENERAL_CONDITIONS[:LONG_PAGES - 2], start=2):
        body = f"<h3>{number + 2}. {title}</h3><p>{html.escape(text)}</p>"
        body += "".join(
            f"<h4>{html.escape(other)}</h4><p>{html.escape(words)}</p>"
            for other, words in GENERAL_CONDITIONS if other != title
        )
        _page(made, body, notice, f"Page {number} of {LONG_PAGES}")
    _page(made, blocks(last, len(first) + 1) + _signatures(paper), notice, f"Page {LONG_PAGES} of {LONG_PAGES}")
    return made


def chat(paper: dict, notice: str) -> pymupdf.Document:
    """A phone screen with one message bubble for each line."""
    bubbles = "".join(
        "<table style='margin:5px 0;width:100%'><tr><td style='background-color:#dcf8c6;padding:9px'>"
        f"{html.escape(line['s'])}</td><td style='width:12%'></td></tr></table>"
        for line in paper["lines"]
    )
    head = f"<p style='background-color:#075e54;color:#ffffff;padding:9px'><b>{html.escape(paper['title'])}</b></p>"
    made = pymupdf.open()
    _page(made, head + bubbles, notice, "", size=(CHAT_WIDTH, CHAT_HEIGHT), background=CHAT_GROUND)
    return made


def _picture(made: pymupdf.Document, scale: float) -> Image.Image:
    pix = made[0].get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)


def screenshot(paper: dict, notice: str) -> Image.Image:
    with chat(paper, notice) as made:
        return _picture(made, 3)


def photo(paper: dict, notice: str) -> Image.Image:
    """The page as a phone would see it on a desk: a little tilted, warmer and darker at one side."""
    with document(paper, notice) as made:
        page = _picture(made, 2.2)
    red, green, blue = page.split()
    page = Image.merge("RGB", (
        red.point(lambda value: int(value * 0.95)), green.point(lambda value: int(value * 0.93)),
        blue.point(lambda value: int(value * 0.88)),
    ))
    shade = Image.new("L", page.size)
    draw = ImageDraw.Draw(shade)
    for x in range(page.width):
        draw.line([(x, 0), (x, page.height)], fill=int(34 * x / page.width))
    page = Image.composite(Image.new("RGB", page.size, (40, 34, 26)), page, shade)
    desk = (112, 96, 78)
    turned = page.rotate(1.6, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=desk)
    framed = Image.new("RGB", (turned.width + 90, turned.height + 90), desk)
    framed.paste(turned, (45, 45))
    return framed


def contents(paper: dict, notice: str) -> bytes:
    """The file a visitor downloads."""
    if paper["style"] in ("chat", "photo"):
        picture = (screenshot if paper["style"] == "chat" else photo)(paper, notice)
        buffer = io.BytesIO()
        picture.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()
    with document(paper, notice) as made:
        made.set_metadata({})
        return made.tobytes(garbage=4, deflate=True, no_new_id=True)


def papers(data: dict):
    for pair in data["pairs"]:
        yield pair["offer"]
        yield pair["contract"]


WORDS = {
    "worse": "worse", "better": "better", "changed": "changed", "cannot_verify": "Cannot verify",
    "only_in_offer": "only in the offer", "only_in_contract": "only in the contract",
}
TERMS = {
    "basic_pay": "basic pay", "allowances": "allowances", "total_pay": "total pay", "daily_hours": "daily hours",
    "days_off": "days off", "job_title": "job title", "contract_length_months": "contract length",
    "probation_days": "probation", "recruitment_fees_paid_by": "who pays the recruitment fee",
    "passport_kept_by_employer": "who keeps the passport", "deductions_permitted": "deductions",
}
SIGNS = {"upfront_fee_demand": "asked to pay money", "original_passport_demand": "original passport asked for",
         "urgency_pressure": "you are being rushed"}


def readme(data: dict) -> str:
    rows = []
    for pair in data["pairs"]:
        shows = "; ".join(f"{TERMS[term]}: {WORDS[verdict]}" for term, verdict in pair["shows"].items())
        warned = ", ".join(TERMS[term] for term in pair["warnings"]) or "none"
        rows.append(
            f"| **{pair['name']}**<br>{pair['note']} | [offer]({pair['offer']['file']}), "
            f"[contract]({pair['contract']['file']}) | {shows or 'no differences'} | {warned} |"
        )
    messages = [
        f"| [{message['name']}]({message['file']}) | "
        f"{', '.join(SIGNS[code] for code in message['signs']) or 'no signs'} |"
        for message in data["messages"]
    ]
    return "\n".join([
        "# Papers to try",
        "",
        "Every paper and message here is **invented**: no real person, company or job. Download a pair, "
        "put the offer and the contract into the check, and compare the result with the table. "
        "It takes about five minutes to try two.",
        "",
        "**The live models have not read these papers yet.** The table says what the comparison shows when "
        "each paper is read correctly; a test checks that with stand-in readers. A live reading may answer "
        "\"Cannot verify\" for a term, which means: look at that line of the paper yourself.",
        "",
        "A term that neither paper states is shown as missing and is left out of the table.",
        "",
        "## Offers and contracts",
        "",
        "| What it is | Files | What SameDeal should show | Warning signs on |",
        "| --- | --- | --- | --- |",
        *rows,
        "",
        "## Recruiter messages",
        "",
        "Paste one into the message check. The table lists what SameDeal's own rules find, which run "
        "without sending anything. If you agree to the fuller check, an AI model and Kariaa read the "
        "message too and may point out more; that has not been run on these. No signs found does not mean "
        "a job is genuine.",
        "",
        "| Message | Signs from our own rules |",
        "| --- | --- |",
        *messages,
        "",
        "Drawn by `python -m samples.draw` from [`data.json`](data.json); edit that, not the files.",
        "",
    ])


def main() -> None:
    data = load()
    drawn: dict[str, bytes] = {paper["file"]: contents(paper, data["notice"]) for paper in papers(data)}
    for message in data["messages"]:
        drawn[message["file"]] = (message["text"] + "\n").encode("utf-8")
    drawn["README.md"] = readme(data).encode("utf-8")
    for name, made in drawn.items():
        (SAMPLES / name).write_bytes(made)
    manifest = {
        "data.json": hashlib.sha256((SAMPLES / "data.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "files": {name: hashlib.sha256(made).hexdigest() for name, made in sorted(drawn.items()) if name != "README.md"},
    }
    (SAMPLES / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    print(f"{len(drawn)} files, {sum(len(made) for made in drawn.values()) / 1024:.0f} KiB")


if __name__ == "__main__":
    main()
