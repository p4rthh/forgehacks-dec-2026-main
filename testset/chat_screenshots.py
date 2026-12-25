"""Draw invented phone chat screenshots and run every photo check on them. Offline, no model call.

    python -m testset.chat_screenshots      how many of 288 are refused, and for what
    python -m testset.chat_screenshots -v   with a few examples of each

A clean screenshot should not be refused. These are drawn, not real phones.
"""
import io
import random
import sys
from collections import Counter

from PIL import Image, ImageDraw, ImageFont

from reader.preprocess import check_page_quality

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
LINES = [
    "Hello, this is the agency.", "Salary 1500 SAR per month", "Food and room free", "8 hours duty, Friday off",
    "Contract 2 years", "No fee for visa", "Job is AC technician in Riyadh", "Send your passport copy today",
    "Overtime paid extra", "Flight ticket by company", "Join next month", "OK sir thank you",
]


def _font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:  # no DejaVu here: the counts may then differ a little
        return ImageFont.load_default(size)


def chat(width=1170, height=2340, dark=False, green=True, pattern=False, card=None, fill=0.6, seed=1):
    rnd = random.Random(seed)
    u = width / 390
    bg = (11, 20, 26) if dark else (236, 229, 221)
    other = (32, 44, 51) if dark else (255, 255, 255)
    mine = ((0, 92, 75) if dark else (217, 253, 211)) if green else other
    ink = (233, 237, 239) if dark else (17, 27, 33)
    img = Image.new("RGB", (width, height), bg)
    d = ImageDraw.Draw(img)
    font, small = _font(int(15 * u)), _font(int(11 * u))
    if pattern:
        line = (24, 34, 41) if dark else (221, 213, 204)
        for _ in range(int(width * height / (60 * u) ** 2)):
            x, y, r = rnd.randrange(width), rnd.randrange(height), int(rnd.uniform(5, 14) * u)
            (d.ellipse if rnd.random() < 0.5 else d.rectangle)((x, y, x + r, y + r), outline=line, width=max(1, int(u)))
    d.rectangle((0, 0, width, int(96 * u)), fill=(32, 44, 51) if dark else (0, 128, 105))
    d.text((int(56 * u), int(58 * u)), "Invented Agency", font=font, fill=(255, 255, 255))
    d.text((int(16 * u), int(14 * u)), "9:41", font=small, fill=(255, 255, 255))
    y, index = int(110 * u), 0
    bottom = int(height - 70 * u)
    limit = y + (bottom - y) * fill
    if card:
        h = int(190 * u)
        d.rounded_rectangle((int(12 * u), y, int(280 * u), y + h), radius=int(10 * u), fill=other)
        if card == "image":
            for row in range(int(140 * u)):
                d.line((int(20 * u), y + int(8 * u) + row, int(272 * u), y + int(8 * u) + row),
                       fill=(90 + row * 100 // int(140 * u), 130, 180))
            d.ellipse((int(60 * u), y + int(40 * u), int(130 * u), y + int(110 * u)), fill=(250, 250, 245))
        else:
            d.rectangle((int(24 * u), y + int(20 * u), int(70 * u), y + int(80 * u)), fill=(220, 60, 50))
            d.text((int(82 * u), y + int(36 * u)), "offer_letter.pdf", font=font, fill=ink)
            d.text((int(82 * u), y + int(58 * u)), "2 pages, 180 kB", font=small, fill=ink)
        d.text((int(24 * u), y + int(160 * u)), "Please see", font=font, fill=ink)
        y += h + int(10 * u)
    while y < limit:
        mine_turn = index % 3 == 2
        texts = [LINES[(index + seed) % len(LINES)]]
        if index % 4 == 1:
            texts.append(LINES[(index + seed + 3) % len(LINES)])
        w = int(max(d.textlength(t, font=font) for t in texts) + 56 * u)
        h = int((22 * len(texts) + 18) * u)
        if y + h > bottom:
            break
        x = width - w - int(12 * u) if mine_turn else int(12 * u)
        d.rounded_rectangle((x, y, x + w, y + h), radius=int(9 * u), fill=mine if mine_turn else other)
        for row, text in enumerate(texts):
            d.text((x + int(10 * u), y + int((8 + 22 * row) * u)), text, font=font, fill=ink)
        d.text((x + w - int(40 * u), y + h - int(15 * u)), "09:41", font=small, fill=(134, 150, 160))
        y += h + int(8 * u)
        index += 1
    d.rectangle((0, bottom, width, height), fill=(32, 44, 51) if dark else (240, 242, 245))
    d.rounded_rectangle((int(10 * u), bottom + int(12 * u), int(330 * u), bottom + int(52 * u)),
                        radius=int(20 * u), fill=(42, 57, 66) if dark else (255, 255, 255))
    d.text((int(30 * u), bottom + int(22 * u)), "Message", font=font, fill=(134, 150, 160))
    return img


def encoded(img, fmt):
    buf = io.BytesIO()
    if fmt == "png":
        img.save(buf, "PNG")
    else:
        img.save(buf, "JPEG", quality=int(fmt[4:]))
    out = Image.open(io.BytesIO(buf.getvalue()))
    out.load()
    return out


SHAPES = {"720": (720, 1600), "1080": (1080, 2340), "1170": (1170, 2340), "1440": (1440, 3120),
          "cropped": (1080, 1200), "long": (1080, 5200)}


def variants():
    for shape, (w, h) in SHAPES.items():
        for dark in (False, True):
            for green in (True, False):
                for pattern in (False, True):
                    for card in (None, "image", "pdf"):
                        for fill in (0.35, 0.95):
                            yield shape, w, h, dark, green, pattern, card, fill


def main():
    totals = {"promise": Counter(), "contract": Counter()}
    refused = {"promise": 0, "contract": 0}
    examples = {}
    n = 0
    for index, (shape, w, h, dark, green, pattern, card, fill) in enumerate(variants()):
        img = chat(w, h, dark, green, pattern, card, fill, seed=index % 7)
        img = encoded(img, ("png", "jpeg80", "jpeg55")[index % 3])
        n += 1
        for side in ("promise", "contract"):
            issues = check_page_quality(img, 1, check_completeness=side == "contract")
            keys = sorted({i.details.get("reason", i.code) for i in issues})
            refused[side] += bool(keys)
            for key in keys:
                totals[side][key] += 1
                examples.setdefault((side, key), []).append(
                    f"{shape} {'dark' if dark else 'light'} {'green' if green else 'white'} "
                    f"{'pattern' if pattern else 'plain'} {card or 'no-card'} fill {fill}")
    print("screenshots", n)
    for side in totals:
        print(side, "refused", refused[side], dict(totals[side]))
    if "-v" in sys.argv:
        for (side, key), rows in examples.items():
            if side == "promise":
                print(" ", key, len(rows), rows[:4])


if __name__ == "__main__":
    main()
