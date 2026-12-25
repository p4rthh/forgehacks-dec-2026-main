"""A full one-page contract is not "page 1 of 2": photos of invented pages on a table."""

from __future__ import annotations

import random
import unittest

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from reader.preprocess import check_page_quality


def page(ending: str, seed: int = 1, *, top: int = 110, letter: int = 17) -> Image.Image:
    """An A4 page of word-shaped marks. ending says how its text stops."""
    rng = random.Random(seed)
    sheet = Image.new("RGB", (1240, 1754), (246, 245, 241))
    draw = ImageDraw.Draw(sheet)
    stop = {"runs on": 1640, "short last lines": 1640, "signature lines": 1420, "closing block": 1300,
            "half a page": 800, "table": 1640}[ending]

    def words(y: int, left: int = 100, right: int = 1140) -> None:
        x = left
        while x < right - 40:
            width = rng.randint(30, 90)
            # letters: upright strokes, so a line of words is not one solid bar
            for stroke in range(x, min(x + width, right), 7):
                draw.rectangle((stroke, y, stroke + 3, y + letter), fill=(30, 30, 30))
            x += width + 16

    y = top
    while y < stop:
        words(y)
        y += 34 if (y // 34) % 4 else 62
    if ending == "short last lines":
        # real small type that stops part way across, such as an e-mail address: not a place to sign
        draw.rectangle((0, 1150, 1240, 1754), fill=(246, 245, 241))
        font = ImageFont.load_default(size=letter)
        for y in range(1160, 1640, 40):
            if y % 160 == 0:
                draw.text((100, y), "recruitment.office.mumbai@example-facilities.example", font=font, fill=(30, 30, 30))
            else:
                words(y)
    if ending == "signature lines":
        for x in (120, 760):
            draw.line((x, 1560, x + 340, 1560), fill=(30, 30, 30), width=3)
            words(1590, x, x + 240)
    if ending == "closing block":
        words(1500, 100, 620)
        words(1545, 100, 520)
    if ending == "table":
        for x in (90, 600, 1150):
            draw.line((x, 700, x, 1680), fill=(30, 30, 30), width=3)
        for row in range(700, 1681, 140):
            draw.line((90, row, 600, row), fill=(30, 30, 30), width=3)
    return sheet


def photo(sheet: Image.Image, desk: tuple[int, int, int], tilt: float) -> Image.Image:
    """The page lying on a desk, with a soft shadow over one side, as a phone would see it."""
    canvas = Image.new("RGB", (1512, 2016), desk)
    paper = sheet.convert("RGBA").rotate(tilt, expand=True, resample=Image.Resampling.BICUBIC)
    paper.thumbnail((1420, 1900), Image.Resampling.LANCZOS)
    canvas.paste(paper, ((1512 - paper.width) // 2, (2016 - paper.height) // 2), paper)
    shade = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(shade).polygon([(0, 0), (520, 0), (180, 2016), (0, 2016)], fill=80)
    return Image.composite(Image.new("RGB", canvas.size, (15, 14, 12)), canvas, shade.filter(ImageFilter.GaussianBlur(40)))


def page_missing(image: Image.Image) -> bool:
    return any(issue.details.get("reason") == "page_missing" for issue in check_page_quality(image, 1))


DESKS = {"grey": (150, 148, 144), "white": (231, 230, 228), "wood": (139, 100, 62), "dark": (28, 28, 30)}


class FinishedPageTests(unittest.TestCase):
    def test_a_finished_page_is_not_called_page_one_of_two(self) -> None:
        for ending in ("signature lines", "closing block", "half a page"):
            for name, desk in DESKS.items():
                for tilt in (0, -8):
                    with self.subTest(ending=ending, desk=name, tilt=tilt):
                        self.assertFalse(page_missing(photo(page(ending), desk, tilt)))

    def test_a_finished_page_lying_sideways_is_not_either(self) -> None:
        image = photo(page("signature lines"), DESKS["grey"], 3).transpose(Image.Transpose.ROTATE_90)
        self.assertFalse(page_missing(image))

    def test_text_that_runs_to_the_bottom_with_nothing_to_close_it_is_still_refused(self) -> None:
        for ending in ("runs on", "table"):
            for name in ("grey", "dark"):
                for tilt in (0, 6):
                    with self.subTest(ending=ending, desk=name, tilt=tilt):
                        self.assertTrue(page_missing(photo(page(ending), DESKS[name], tilt)))

    def test_an_unfinished_page_is_refused_however_it_lies(self) -> None:
        image = photo(page("runs on"), DESKS["grey"], 3).transpose(Image.Transpose.ROTATE_90)
        self.assertTrue(page_missing(image))

    def test_a_finished_page_upside_down_is_told_to_check_the_way_up(self) -> None:
        # Code cannot tell which way up a page is, so the refusal has to say it might be that.
        image = photo(page("signature lines"), DESKS["grey"], 0).rotate(180)
        said = [issue.message for issue in check_page_quality(image, 1) if issue.details.get("reason") == "page_missing"]
        self.assertEqual(len(said), 1)
        self.assertIn("upside down", said[0])

    def test_small_type_that_stops_part_way_across_is_not_a_signature_line(self) -> None:
        for letter in (14, 17, 20, 24):
            with self.subTest(letter=letter):
                self.assertTrue(page_missing(photo(page("short last lines", letter=letter), DESKS["grey"], 0)))

    def test_a_page_one_under_a_tall_heading_is_not_taken_for_a_short_page(self) -> None:
        self.assertTrue(page_missing(photo(page("runs on", top=520), DESKS["grey"], 0)))

    def test_a_shadow_across_the_page_is_not_a_closing_gap(self) -> None:
        sheet = page("runs on")
        band = sheet.crop((40, 1330, 1200, 1490)).point(lambda v: int(v * 0.45))
        sheet.paste(band, (40, 1330))
        self.assertTrue(page_missing(photo(sheet, DESKS["grey"], 0)))


if __name__ == "__main__":
    unittest.main()
