"""A chat screenshot is not a photograph: no glare, shadow or paper edge to refuse it for. Invented chats."""

from __future__ import annotations

import io
import unittest

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from reader.preprocess import _is_screenshot, check_page_quality
from testset import chat_screenshots

LIGHT = {"wall": (236, 229, 221), "theirs": (255, 255, 255), "mine": (217, 253, 211), "ink": (17, 27, 33),
         "bar": (0, 128, 105)}
DARK = {"wall": (11, 20, 26), "theirs": (32, 44, 51), "mine": (0, 92, 75), "ink": (233, 237, 239),
        "bar": (32, 44, 51)}


def chat(width=1170, height=2340, theme=LIGHT, messages=8, card=False) -> Image.Image:
    unit = width / 390
    image = Image.new("RGB", (width, height), theme["wall"])
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(int(15 * unit))
    draw.rectangle((0, 0, width, int(96 * unit)), fill=theme["bar"])
    y = int(110 * unit)
    if card:
        draw.rounded_rectangle((int(12 * unit), y, int(280 * unit), y + int(190 * unit)), 10 * unit, theme["theirs"])
        draw.rectangle((int(24 * unit), y + int(20 * unit), int(70 * unit), y + int(80 * unit)), fill=(220, 60, 50))
        y += int(200 * unit)
    for number in range(messages):
        left, right = (90, 378) if number % 3 == 2 else (12, 300)
        fill = theme["mine"] if number % 3 == 2 else theme["theirs"]
        draw.rounded_rectangle((int(left * unit), y, int(right * unit), y + int(40 * unit)), 9 * unit, fill)
        draw.text((int((left + 10) * unit), y + int(10 * unit)), "Salary 1500 SAR per month", theme["ink"], font)
        y += int(48 * unit)
    draw.rectangle((0, height - int(70 * unit), width, height), fill=(240, 242, 245) if theme is LIGHT else theme["bar"])
    return image


def recompressed(image: Image.Image, quality: int) -> Image.Image:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality)
    again = Image.open(io.BytesIO(buffer.getvalue()))
    again.load()
    return again


def reasons(image: Image.Image, *, contract: bool = False) -> set[str]:
    issues = check_page_quality(image, 1, check_completeness=contract)
    return {str(issue.details.get("reason", issue.code)) for issue in issues}


class ScreenshotTests(unittest.TestCase):
    def test_chats_are_not_refused(self) -> None:
        cases = {
            "light": chat(),
            "light, narrow": chat(720, 1600),
            "light, one message": chat(messages=1),
            "light, cropped with a file card": chat(1080, 1200, messages=1, card=True),
            "light, long scroll": chat(1080, 5200, messages=30),
            "dark": chat(theme=DARK),
            "dark, one message": chat(theme=DARK, messages=1),
        }
        for name, image in cases.items():
            for quality in (None, 80, 55):
                with self.subTest(name, jpeg=quality):
                    shown = image if quality is None else recompressed(image, quality)
                    self.assertEqual(reasons(shown), set())
                    self.assertEqual(reasons(shown, contract=True), set())

    def test_dense_narrow_chats_saved_as_jpeg_and_short_crops_with_one_card(self) -> None:
        cases = {
            "dense, light": (720, 1600, False, "jpeg80", None, 0.95),
            "dense, dark": (720, 1600, True, "jpeg80", None, 0.95),
            "crop with one card, light": (1080, 1200, False, "jpeg55", "image", 0.35),
            "crop with one card, dark": (1080, 1200, True, "jpeg80", "pdf", 0.35),
        }
        for name, (width, height, dark, fmt, card, fill) in cases.items():
            with self.subTest(name):
                drawn = chat_screenshots.chat(width, height, dark, card=card, fill=fill)
                shown = chat_screenshots.encoded(drawn, fmt)
                self.assertEqual(reasons(shown, contract=True), set())

    def test_one_box_on_a_flat_picture_without_an_apps_bars_is_not_a_screen(self) -> None:
        def card(top=None, bottom=None) -> Image.Image:
            image = Image.new("RGB", (1080, 1200), (222, 222, 222))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((30, 300, 800, 700), 20, (255, 255, 255))
            if top:
                draw.rectangle((0, 0, 1080, 130), fill=top)
            if bottom:
                draw.rectangle((0, 1080, 1080, 1200), fill=bottom)
            return image

        self.assertTrue(_is_screenshot(card(top=(0, 128, 105), bottom=(245, 245, 245))))
        for name, image in (("no bars", card()), ("a top bar only", card(top=(0, 128, 105))),
                            ("bars like the ground", card(top=(224, 224, 224), bottom=(220, 220, 220)))):
            with self.subTest(name):
                self.assertFalse(_is_screenshot(image))

    def test_a_cut_off_page_on_a_plain_desk_is_not_an_app_with_one_card(self) -> None:
        for desk, paper in ((20, 232), (3, 230), (25, 215), (120, 232)):
            page = Image.new("RGB", (1200, 1600), (desk,) * 3)
            draw = ImageDraw.Draw(page)
            draw.rectangle((0, 160, 1200, 1440), fill=(paper,) * 3)
            draw.rectangle((40, 700, 560, 900), fill=(min(255, paper + 20),) * 3)
            for y in range(260, 1400, 220):
                draw.text((0, y), "The worker is paid 1500 SAR each month and gets one day off a week.",
                          (25, 25, 25), ImageFont.load_default(36))
            for quality in (None, 70):
                with self.subTest(desk=desk, paper=paper, jpeg=quality):
                    self.assertFalse(_is_screenshot(page if quality is None else recompressed(page, quality)))

    def test_a_striped_table_saved_small_is_not_a_dense_chat(self) -> None:
        # Phone shaped with plain top and bottom rows, and as flat as a dense chat: only the
        # stripes reaching both sides tell it apart. A light spot fades over them.
        page = Image.new("RGB", (1080, 2340), (222, 222, 222))
        draw = ImageDraw.Draw(page)
        for number, y in enumerate(range(160, 2200, 120)):
            if number % 2:
                draw.rectangle((20, y, 1060, y + 120), fill=(200, 200, 200))
            draw.text((90, y + 40), "The worker is paid 1500 SAR each month and gets one day off.", (25, 25, 25),
                      ImageFont.load_default(34))
        spot = Image.new("L", page.size, 0)
        ImageDraw.Draw(spot).ellipse((300, 900, 800, 1400), fill=255)
        page.paste((255, 255, 255), (0, 0), spot.filter(ImageFilter.GaussianBlur(60)))
        for quality in (10, 35, 55):
            with self.subTest(jpeg=quality):
                self.assertFalse(_is_screenshot(recompressed(page, quality)))

    def test_the_same_picture_with_camera_noise_is_checked_as_a_photo(self) -> None:
        noise = Image.effect_noise((1170, 2340), 4).convert("RGB")
        photographed = ImageChops.add(chat(), noise, 1.0, -128)
        self.assertIn("glare", reasons(photographed))

    def test_a_glare_blob_that_fades_out_is_still_refused(self) -> None:
        # Phone-shaped with plain top and bottom rows, so only the fading edge tells it from a screen.
        page = Image.new("RGB", (1080, 2340), (225, 225, 225))
        draw = ImageDraw.Draw(page)
        for y in range(200, 2100, 90):
            draw.text((90, y), "The worker is paid 1500 SAR each month.", (20, 20, 20), ImageFont.load_default(40))
        blob = Image.new("L", page.size, 0)
        glow = ImageDraw.Draw(blob)
        for step in range(64):
            radius = 420 - step * 4
            glow.ellipse((540 - radius, 1100 - radius, 540 + radius, 1100 + radius), fill=min(255, step * 4 + 3))
        page.paste((255, 255, 255), (0, 0), blob)
        self.assertIn("glare", reasons(page))

    def test_what_only_looks_a_little_like_a_screen_is_not_one(self) -> None:
        noise = Image.effect_noise((1080, 810), 8).convert("RGB")
        pasted = Image.new("RGB", (1080, 2340), (40, 40, 40))  # a camera photo on a tall plain canvas
        pasted.paste(noise, (0, 700))
        striped = Image.new("RGB", (1080, 1080), (200, 200, 200))  # one band across a plain picture
        ImageDraw.Draw(striped).rectangle((0, 500, 1080, 520), fill=(60, 60, 60))
        for name, image in (("photo on a canvas", pasted), ("one stripe", striped),
                            ("16:9 flat picture", Image.new("RGB", (1080, 1920), (200, 200, 200)))):
            with self.subTest(name):
                self.assertFalse(_is_screenshot(image))

    def test_a_dim_flat_picture_without_bright_writing_is_still_too_dark(self) -> None:
        dim = Image.eval(chat(), lambda value: value * 2 // 5)
        self.assertIn("too_dark", reasons(dim))


if __name__ == "__main__":
    unittest.main()
