"""Fill the 12 fresh cases onto their forms. Run: python -m testset.fresh.build

The committed pages are the test data. Rendering depends on installed fonts, so do
not rebuild them once the final accuracy run has started. No model is called.
"""

import io
import json
import math
import os
from pathlib import Path
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter
import pymupdf

from testset.fresh.specs import CASES, FORMS, NS, ORDER

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DPI = 150
FONT_DIR = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
HAND_FONT = "Inkfree.ttf"          # Latin digits; Arabic falls back to the built-in Naskh
INK = (28, 48, 130)
TYPED = (22, 22, 22)


def _html_box(page, rect, html, css=""):
    """Put html in rect and return the height it used. Refuses to shrink the text."""
    archive = pymupdf.Archive(str(FONT_DIR)) if FONT_DIR.is_dir() else None
    spare, scale = page.insert_htmlbox(rect, html, css=css, archive=archive, scale_low=1)
    if spare < 0:
        raise ValueError(f"block does not fit on the page: {html[:60]}")
    return rect.height - spare


def _coloured(mask, colour):
    ink = Image.new("RGBA", mask.size, colour + (0,))
    ink.putalpha(mask)
    return ink


def _text_mask(value, size, css=""):
    """The written value as a tight mask: white where the ink is."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=44)
    if all(ord(char) < 128 for char in value):
        html = f'<div style="font-size:{size}px">{value}</div>'
    else:
        html = f'<div dir="rtl" style="font-size:{size}px">{value}</div>'
    _html_box(page, pymupdf.Rect(4, 2, 416, 44), html, css)
    pixmap = page.get_pixmap(dpi=DPI)
    gray = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples).convert("L")
    mask = ImageChops.invert(gray)
    return mask.crop(mask.getbbox())


def _handwriting(value, rng):
    """One blank's entry as an ink-coloured, unevenly drawn image."""
    css = f"@font-face {{font-family: hand; src: url({HAND_FONT});}} div {{font-family: hand, serif;}}"
    mask = _text_mask(value, 12.5, css if (FONT_DIR / HAND_FONT).is_file() else "")
    pad = 7
    canvas = Image.new("L", (mask.width + 2 * pad, mask.height + 2 * pad), 0)
    canvas.paste(mask, (pad, pad))
    # Wobble the baseline a little, strip by strip.
    wavy = Image.new("L", canvas.size, 0)
    phase, size = rng.uniform(0, 6.3), rng.uniform(0.8, 1.8)
    for x in range(0, canvas.width, 3):
        shift = round(size * math.sin(x / 23 + phase))
        wavy.paste(canvas.crop((x, 0, x + 3, canvas.height)), (x, shift))
    wavy = wavy.rotate(rng.uniform(-2.5, 2.5), resample=Image.Resampling.BICUBIC, expand=True)
    return _coloured(wavy.crop(wavy.getbbox()), INK)


def _source_page(reference):
    if reference.startswith("pdf:"):
        _, name, index = reference.split(":")
        pixmap = pymupdf.open(ROOT / name)[int(index)].get_pixmap(dpi=DPI, alpha=False)
        return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    return Image.open(ROOT / reference).convert("RGB")


def render_page(case, number, rng):
    """One page of the case's form with its blanks filled in."""
    form = FORMS[case.form]
    image = _source_page(form.pages[number - 1])
    pen = ImageDraw.Draw(image)
    for name, slot in form.slots.items():
        value = case.fills.get(name)
        if slot.page != number or (value is None and not slot.always_erase):
            continue
        if slot.erase:
            pen.rectangle(slot.erase, fill=(255, 255, 255))
        if value is None:
            continue
        if case.case_type == "handwriting_style":
            ink = _handwriting(value, rng)
        else:
            ink = _coloured(_text_mask(value, 10.5), TYPED)
        centre = (slot.left + slot.right) // 2
        x = max(8, min(image.width - ink.width - 8, centre - ink.width // 2))
        image.paste(ink, (x, slot.bottom - ink.height + 3), ink)
    for page, top, line in case.english:
        if page == number:
            doc = pymupdf.open()
            sheet = doc.new_page(width=250, height=60)
            _html_box(sheet, pymupdf.Rect(0, 0, 250, 60), f'<div style="font-size:10px">{line}</div>')
            pixmap = sheet.get_pixmap(dpi=DPI)
            column = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            image.paste(column, (96, top), ImageChops.invert(column.convert("L")))
    return image


def stamp(image, rng, near):
    """An ink seal and a signature, touching the written lines without hiding them."""
    layer = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    colour = rng.choice([(74, 40, 140), (30, 80, 150), (150, 40, 50)])
    draw.ellipse((10, 10, 290, 290), outline=colour + (150,), width=6)
    draw.ellipse((48, 48, 252, 252), outline=colour + (130,), width=3)
    words = _text_mask("مكتب التصديق - نسخة وهمية", 11)
    layer.paste(Image.new("RGBA", words.size, colour + (255,)),
                ((300 - words.width) // 2, (300 - words.height) // 2), words.point(lambda v: int(v * 0.65)))
    layer = layer.rotate(rng.uniform(-25, 25), resample=Image.Resampling.BICUBIC)
    x = max(20, min(image.width - 320, near[0] - 250))
    y = max(20, min(image.height - 320, near[1] - 60))
    image.paste(layer, (x, y), layer)
    pen = ImageDraw.Draw(image, "RGBA")
    points = [(x + 60 + 11 * i + rng.randint(-8, 8), y + 250 + rng.randint(-24, 24)) for i in range(22)]
    pen.line(points, fill=INK + (170,), width=3, joint="curve")
    return image


def lower_contrast(image):
    paper = Image.new("RGB", image.size, (214, 208, 194))
    return Image.blend(image, paper, 0.42)


def _solve(matrix, vector):
    size = len(vector)
    rows = [row + [value] for row, value in zip(matrix, vector)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(rows[r][col]))
        rows[col], rows[pivot] = rows[pivot], rows[col]
        for r in range(size):
            if r != col:
                factor = rows[r][col] / rows[col][col]
                rows[r] = [a - factor * b for a, b in zip(rows[r], rows[col])]
    return [rows[i][size] / rows[i][i] for i in range(size)]


def _blank_patch(photo, rng):
    """A centre for the glare with no writing near it: the fewest dark pixels around the spot."""
    dark = photo.convert("L").point(lambda value: 255 if value < 120 else 0)
    centres = [(x, y) for x in range(240, photo.width - 239, 40) for y in range(230, photo.height - 229, 40)]
    rng.shuffle(centres)  # so equally blank patches are not always the same one
    return min(centres, key=lambda c: dark.crop((c[0] - 150, c[1] - 116, c[0] + 150, c[1] + 116)).histogram()[255])


def phone_photo(image, rng):
    """The page photographed on a table, degraded as testset/hard/method.md describes its 1280 px slice:
    keystone tilt of 4 to 7 degrees, fold shadow, glare, slight blur, warm light, JPEG quality 52 to 60."""
    width, height = 960, 1280
    table = rng.choice([(82, 62, 46), (60, 64, 70), (96, 80, 62)])
    jitter = lambda: rng.randint(-16, 16)
    corners = [(96 + jitter(), 96 + jitter()), (width - 96 + jitter(), 96 + jitter()),
               (width - 96 + jitter(), height - 96 + jitter()), (96 + jitter(), height - 96 + jitter())]
    angle = math.radians(rng.choice([-1, 1]) * rng.uniform(4, 7))
    cos, sin = math.cos(angle), math.sin(angle)
    corners = [(width / 2 + (x - width / 2) * cos - (y - height / 2) * sin,
                height / 2 + (x - width / 2) * sin + (y - height / 2) * cos) for x, y in corners]
    # A fold across the page: darker along the crease, fading out on both sides.
    crease = Image.new("L", image.size, 0)
    at = int(image.height * rng.uniform(0.38, 0.62))
    ImageDraw.Draw(crease).rectangle((0, at - 14, image.width, at + 14), fill=90)
    image = Image.composite(Image.new("RGB", image.size, (70, 66, 60)), image,
                            crease.filter(ImageFilter.GaussianBlur(16)))
    source = [(0, 0), (image.width, 0), (image.width, image.height), (0, image.height)]
    matrix, vector = [], []
    for (x, y), (u, v) in zip(corners, source):
        matrix += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        vector += [u, v]
    coefficients = _solve(matrix, vector)
    size = (width, height)
    warped = image.transform(size, Image.Transform.PERSPECTIVE, coefficients, Image.Resampling.BICUBIC)
    cover = Image.new("L", image.size, 255).transform(size, Image.Transform.PERSPECTIVE, coefficients)
    photo = Image.composite(warped, Image.new("RGB", size, table), cover)
    # Shadow falling from one side.
    ramp = Image.linear_gradient("L").rotate(rng.choice([90, -90])).resize(size)
    photo = Image.composite(Image.blend(photo, Image.new("RGB", size, (20, 18, 16)), 0.24), photo, ramp)
    photo = ImageChops.multiply(photo, Image.new("RGB", size, (255, 238, 214)))  # warm indoor light
    # A lamp reflection, added after the warm light so that it can wash out to white, as the hard
    # set's photos do. It goes on the blankest patch of the page: a hidden clause would make the
    # truth file wrong.
    spot = Image.new("L", size, 0)
    cx, cy = _blank_patch(photo, rng)
    ImageDraw.Draw(spot).ellipse((cx - 96, cy - 66, cx + 96, cy + 66), fill=255)
    photo = Image.composite(Image.new("RGB", size, (255, 255, 253)), photo, spot.filter(ImageFilter.GaussianBlur(24)))
    photo = photo.filter(ImageFilter.GaussianBlur(0.5))
    buffer = io.BytesIO()
    photo.save(buffer, "JPEG", quality=rng.randint(52, 60))
    return Image.open(buffer).convert("RGB")


def _evidence(case, truth):
    """The words and page behind each stated fact: what was written in, then what is printed."""
    form = FORMS[case.form]
    found = {name: [] for name in ORDER}
    for name, slot in form.slots.items():
        if name in case.fills:
            for fact in slot.facts:
                found[fact].append({"page": slot.page, "text": f"{slot.label}: {case.fills[name]}", "filled": True})
    for fact, lines in form.printed.items():
        found[fact] += [{"page": page, "text": words, "filled": False} for page, words in lines]
    return {name: (found[name] or None) if truth[name] != NS else None for name in ORDER}


def build(out=HERE):
    truth_file = {}
    (out / "promises").mkdir(parents=True, exist_ok=True)
    for case in CASES:
        form = FORMS[case.form]
        rng = random.Random(f"samedeal-fresh-{case.case_id[1:]}")
        folder = out / "cases" / case.case_id
        folder.mkdir(parents=True, exist_ok=True)
        truth = dict(zip(ORDER, case.truth))
        anchor = form.slots.get("salary") or form.slots["worker"]
        for number in range(1, len(form.pages) + 1):
            image = render_page(case, number, rng)
            if case.case_type == "stamped":
                if number == anchor.page:
                    image = stamp(image, rng, (anchor.left, anchor.bottom))
                if case.low_contrast:
                    image = lower_contrast(image)
            elif case.case_type == "phone_photo_1280":
                image = phone_photo(image, rng)
            image.save(folder / f"page_{number}.png", optimize=True)
        (out / "promises" / f"{case.case_id}.txt").write_text(case.message + "\n", encoding="utf-8", newline="\n")
        truth_file[case.case_id] = {
            "case_id": case.case_id,
            "case_type": case.case_type,
            "country": form.country,
            "template": case.form,
            "num_pages": len(form.pages),
            "truth": truth,
            "evidence": _evidence(case, truth),
            "promise": dict(zip(ORDER, case.promise)),
            "promise_file": f"promises/{case.case_id}.txt",
            "promise_relation": case.relation,
            "ar_en_disagree": list(case.ar_en_disagree),
            "source": {"link": form.link, "note": form.link_note, "seen_in_hard_set": True,
                       "form_added": "2026-12-22"},
        }
    (out / "truth.json").write_text(
        json.dumps(truth_file, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    build()
