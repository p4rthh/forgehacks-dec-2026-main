"""Uploads as people bring them: phone formats, large pictures, long contracts, and attacks."""

import io
import json
import math
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

import pymupdf
from PIL import Image
from pillow_heif import from_pillow

from api import check_server, convert
from api.check_server import (
    CheckError, MAX_INPUT_PIXELS, MAX_PAGE_PIXELS, MAX_PDF_PAGES, _run_message_check, _upload,
)
from reader.adapters import GeminiVisionAdapter, OpenAICompatibleVisionAdapter
from reader.preprocess import MAX_PDF_PIXELS, MAX_SIDE_PIXELS, _prepare_model_image, load_document_pages, page_shrink


def picture(size=(1200, 900), color="white", mode="RGB") -> Image.Image:
    return Image.new(mode, size, color)


def encoded(image: Image.Image, kind: str, **options) -> bytes:
    stream = io.BytesIO()
    if kind == "HEIF":
        from_pillow(image).save(stream, format="HEIF", **options)
    else:
        image.save(stream, format=kind, **options)
    return stream.getvalue()


def pdf(pages: int, width: float = 595, height: float = 842) -> bytes:
    with pymupdf.open() as document:
        for number in range(1, pages + 1):
            page = document.new_page(width=width, height=height)
            page.insert_text((50, 60), f"Invented clause on page {number}.")
        return document.tobytes()


def opened(upload) -> Image.Image:
    return Image.open(io.BytesIO(upload.contents))


def png_header(width: int, height: int) -> bytes:
    """A tiny PNG that claims a huge picture."""
    def chunk(name: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"\0")) + chunk(b"IEND", b"")


def sent_request(adapter, pages) -> dict:
    """The request body an adapter would send, without sending it."""
    sent = []

    def stop(request, timeout=None):
        sent.append(json.loads(request.data))
        raise OSError("not sent")

    with patch("reader.adapters.urllib.request.urlopen", stop), patch("reader.adapters.get_backend_api_key", lambda _: "k"):
        try:
            adapter.read_document(pages=pages, mode="direct_original")
        except OSError:
            pass
    return sent[0]


def gemini_request(pages) -> dict:
    return sent_request(GeminiVisionAdapter(), pages)


def adaption_request(pages) -> dict:
    return sent_request(OpenAICompatibleVisionAdapter(model_id="invented"), pages)


class PictureFormats(unittest.TestCase):
    def refused(self, contents: bytes, code: str) -> None:
        with self.assertRaises(CheckError) as caught:
            _upload(contents, allow_pdf=True, document="contract")
        self.assertEqual(caught.exception.code, code)

    def test_heic_webp_and_gif_become_jpeg(self) -> None:
        for kind in ("HEIF", "WEBP", "GIF"):
            with self.subTest(kind=kind):
                upload = _upload(encoded(picture(), kind), allow_pdf=True, document="promise")
                self.assertEqual(upload.extension, ".jpg")
                with opened(upload) as image:
                    self.assertEqual((image.format, image.size), ("JPEG", (1200, 900)))

    def test_png_and_jpeg_of_ordinary_size_pass_untouched(self) -> None:
        for kind in ("PNG", "JPEG"):
            with self.subTest(kind=kind):
                contents = encoded(picture(), kind)
                self.assertIs(_upload(contents, allow_pdf=True, document="promise").contents, contents)

    def test_a_phone_jpeg_with_a_second_picture_is_one_page(self) -> None:
        contents = encoded(picture(), "MPO", save_all=True, append_images=[picture((300, 225), "gray")])
        upload = _upload(contents, allow_pdf=True, document="contract")
        self.assertEqual(upload.extension, ".jpg")

    def test_turn_stored_in_the_file_is_applied(self) -> None:
        exif = Image.Exif()
        exif[0x0112] = 6  # turn a quarter to the right
        for kind in ("WEBP", "HEIF"):
            with self.subTest(kind=kind):
                contents = encoded(picture((1200, 900)), kind, exif=exif.tobytes())
                with opened(_upload(contents, allow_pdf=True, document="promise")) as image:
                    self.assertEqual(image.size, (900, 1200))

    def test_a_large_turned_photo_is_shrunk_and_turned(self) -> None:
        exif = Image.Exif()
        exif[0x0112] = 6
        upload = _upload(encoded(picture((5712, 4284)), "JPEG", exif=exif.tobytes()), allow_pdf=True, document="contract")
        with opened(upload) as image:
            self.assertGreater(image.height, image.width)
            self.assertLessEqual(image.width * image.height, MAX_PAGE_PIXELS)
            self.assertNotEqual(image.getexif().get(0x0112), 6)

    def test_see_through_parts_become_white_paper(self) -> None:
        contents = encoded(picture(color=(0, 0, 0, 0), mode="RGBA"), "WEBP", lossless=True)
        with opened(_upload(contents, allow_pdf=True, document="promise")) as image:
            self.assertEqual(image.getpixel((600, 450)), (255, 255, 255))

    def test_a_large_photo_is_made_smaller_not_refused(self) -> None:
        for kind, size in (("JPEG", (5712, 4284)), ("PNG", (1080, 30000)), ("JPEG", (4284, 5712))):
            with self.subTest(kind=kind, size=size):
                upload = _upload(encoded(picture(size), kind), allow_pdf=True, document="contract")
                with opened(upload) as image:
                    self.assertLessEqual(image.width * image.height, MAX_PAGE_PIXELS)
                    self.assertGreater(image.width * image.height, MAX_PAGE_PIXELS * 0.98)
                    self.assertEqual(image.width > image.height, size[0] > size[1])

    def test_a_picture_too_large_to_decode_is_refused_from_its_header(self) -> None:
        self.assertGreater(8000 * 8000, MAX_INPUT_PIXELS)
        for name, contents in (
            ("png", png_header(8000, 8000)),
            ("png bomb", png_header(60000, 60000)),
            ("gif", b"GIF89a" + struct.pack("<HH", 60000, 60000) + b"\x00\x00\x00,\x00\x00\x00\x00"
                    + struct.pack("<HH", 60000, 60000) + b"\x00\x02\x02D\x01\x00;"),
            ("webp", encoded(picture((8000, 8000)), "WEBP", quality=1)),
        ):
            with self.subTest(name=name):
                self.refused(contents, "image_size_limit")

    def test_size_is_checked_before_anything_is_decoded(self) -> None:
        exif = Image.Exif()
        exif[0x0112] = 6  # turning it would mean decoding it
        for kind in ("HEIF", "WEBP", "JPEG"):
            contents = encoded(picture(), kind, exif=exif.tobytes())
            with self.subTest(kind=kind), patch.object(convert, "MAX_INPUT_PIXELS", 1000):
                with patch.object(Image.Image, "load", side_effect=AssertionError("decoded")) as load:
                    with patch("PIL.ImageFile.ImageFile.load", side_effect=AssertionError("decoded")) as load_file:
                        with self.assertRaisesRegex(convert.Refused, "image_size_limit"):
                            convert.convert(contents)
                load.assert_not_called()
                load_file.assert_not_called()

    def test_strips_that_cannot_be_made_smaller_are_refused(self) -> None:
        for name, contents in (
            ("one pixel wide", png_header(1, 50_000_000)),
            ("very long", png_header(300, 80_000)),
        ):
            with self.subTest(name=name):
                self.refused(contents, "image_size_limit")

    def test_moving_heif_brands_are_not_taken(self) -> None:
        for brand in (b"msf1", b"hevc", b"hevx"):
            with self.subTest(brand=brand):
                self.refused(b"\0\0\0\x18ftyp" + brand + b"\0" * 64, "unsupported_file_type")

    def test_the_second_picture_of_a_phone_jpeg_is_not_passed_on(self) -> None:
        second = picture((300, 225), "gray")
        contents = encoded(picture(), "MPO", save_all=True, append_images=[second])
        with patch.object(check_server, "check_message", return_value={"state": "could_not_check"}) as check:
            _run_message_check({"message_file": contents, "consent": b"false"})
        sent = check.call_args.kwargs["image"]
        self.assertEqual(sent.count(b"\xff\xd8\xff"), 1)

    def test_moving_pictures_are_refused(self) -> None:
        frames = [picture(color="white"), picture(color="black")]
        for kind in ("GIF", "WEBP"):
            with self.subTest(kind=kind):
                contents = encoded(frames[0], kind, save_all=True, append_images=frames[1:])
                self.refused(contents, "unsupported_file_type")

    def test_damaged_pictures_are_refused(self) -> None:
        heic = encoded(picture(), "HEIF")
        for name, contents in (
            ("cut heic", heic[: len(heic) // 2]),
            ("empty heic", b"\0\0\0\x18ftypheic" + b"\0" * 64),
            ("webp", b"RIFF\x10\0\0\0WEBPjunkjunk"),
            ("gif", b"GIF89a"),
        ):
            with self.subTest(name=name):
                self.refused(contents, "invalid_image")

    def test_other_iso_media_are_not_taken_for_pictures(self) -> None:
        for brand in (b"avif", b"qt  ", b"mp42"):
            with self.subTest(brand=brand):
                self.refused(b"\0\0\0\x18ftyp" + brand + b"\0" * 64, "unsupported_file_type")

    def test_a_decoder_that_crashes_or_hangs_does_not_reach_the_service(self) -> None:
        contents = encoded(picture(), "WEBP")
        crashed = subprocess.CompletedProcess([], -11, b"", b"Segmentation fault")
        with patch.object(check_server.subprocess, "run", return_value=crashed):
            self.refused(contents, "invalid_image")
        with patch.object(check_server.subprocess, "run", side_effect=subprocess.TimeoutExpired([], 20)):
            self.refused(contents, "invalid_image")

    def test_a_heic_message_picture_is_read_as_jpeg(self) -> None:
        with patch.object(check_server, "check_message", return_value={"state": "could_not_check"}) as check:
            _run_message_check({"message_file": encoded(picture(), "HEIF"), "consent": b"false"})
        self.assertEqual(check.call_args.kwargs["image_mime"], "image/jpeg")
        self.assertTrue(check.call_args.kwargs["image"].startswith(b"\xff\xd8\xff"))


class LongContracts(unittest.TestCase):
    def pages(self, contents: bytes, **env: str):
        with TemporaryDirectory() as directory, patch.dict(os.environ, env):
            path = Path(directory) / "contract.pdf"
            path.write_bytes(contents)
            return load_document_pages(path)[0]

    def test_page_limit(self) -> None:
        self.assertEqual(MAX_PDF_PAGES, 20)
        self.assertEqual(_upload(pdf(MAX_PDF_PAGES), allow_pdf=True, document="contract").extension, ".pdf")
        with self.assertRaises(CheckError) as caught:
            _upload(pdf(MAX_PDF_PAGES + 1), allow_pdf=True, document="contract")
        self.assertEqual(caught.exception.code, "too_many_pages")

    def test_large_pages_are_drawn_smaller_within_the_caps(self) -> None:
        # A page as large as a phone photo, and many A2 pages: all over the caps at 200 dpi.
        for count, width, height in ((1, 3024, 4032), (1, 14400, 14400), (10, 1190, 1684)):
            with self.subTest(count=count, width=width):
                contents = pdf(count, width, height)
                self.assertEqual(_upload(contents, allow_pdf=True, document="contract").extension, ".pdf")
                pages = self.pages(contents)
                sizes = [page.original_width * page.original_height for page in pages]
                self.assertLessEqual(max(sizes), MAX_PAGE_PIXELS)
                self.assertLessEqual(sum(sizes), MAX_PDF_PIXELS)
                self.assertGreater(min(sizes), min(MAX_PAGE_PIXELS, MAX_PDF_PIXELS // count) * 0.98)

    def test_a_page_shape_cannot_pass_the_caps(self) -> None:
        # Rounding a very narrow side up to one pixel must not let the other side grow without bound.
        for count, width, height in ((1, 0.001, 1e9), (20, 3, 1e7), (1, 3, 1e7), (5, 50, 100_000), (5, 1, 30_000)):
            with self.subTest(count=count, width=width, height=height), self.assertRaises(ValueError):
                page_shrink(width, height, count)
        for width, height in ((float("inf"), float("inf")), (1e155, 1e155), (float("nan"), 10), (0, 10)):
            with self.subTest(width=width), self.assertRaises(ValueError):
                page_shrink(width, height, 1)
        for count in (1, 5, 20):
            for width, height in ((595, 842), (3, 800), (40, 4000), (14400, 14400), (400, 9000)):
                with self.subTest(count=count, width=width, height=height):
                    scale = 200 / 72 * page_shrink(width, height, count)
                    drawn = math.ceil(width * scale) * math.ceil(height * scale)
                    self.assertLessEqual(drawn, min(MAX_PAGE_PIXELS, MAX_PDF_PIXELS // count))

    def test_such_a_pdf_is_refused(self) -> None:
        # A page box far longer than anything printable, which the library takes as written.
        with pymupdf.open() as document:
            document.new_page().insert_text((1, 10), "x")
            document.xref_set_key(document[0].xref, "MediaBox", "[0 0 3 10000000]")
            contents = document.tobytes()
        with self.assertRaises(CheckError) as caught:
            _upload(contents, allow_pdf=True, document="contract")
        self.assertEqual(caught.exception.code, "image_size_limit")

    def test_an_ordinary_page_is_drawn_at_the_same_size_as_before(self) -> None:
        page = self.pages(pdf(MAX_PDF_PAGES))[0]
        self.assertEqual((page.original_width, page.original_height), (1653, 2339))

    def test_up_to_four_pages_go_to_the_model_as_png_as_before(self) -> None:
        pages = self.pages(pdf(4), SAMEDEAL_MODEL_IMAGE="")
        self.assertEqual({page.mime_type for page in pages}, {"image/png"})
        self.assertTrue(all(page.png_bytes.startswith(b"\x89PNG") for page in pages))

    def test_longer_contracts_go_as_jpeg_at_the_same_size(self) -> None:
        pages = self.pages(pdf(5), SAMEDEAL_MODEL_IMAGE="")
        self.assertEqual({page.mime_type for page in pages}, {"image/jpeg"})
        self.assertTrue(all(page.png_bytes.startswith(b"\xff\xd8\xff") for page in pages))
        self.assertEqual((pages[0].width, pages[0].height), (1653, 2339))

    def test_the_one_setting_changes_format_and_size(self) -> None:
        page = self.pages(pdf(1), SAMEDEAL_MODEL_IMAGE="jpeg:80:1200")[0]
        self.assertEqual((page.mime_type, max(page.width, page.height)), ("image/jpeg", 1200))
        self.assertEqual(page.original_height, 2339)

    def test_more_detail_is_asked_of_gemini_only_when_set(self) -> None:
        for value, expected in (("", None), ("png+ultra_high", "MEDIA_RESOLUTION_ULTRA_HIGH")):
            with self.subTest(value=value):
                pages = self.pages(pdf(1), SAMEDEAL_MODEL_IMAGE=value)
                sent = gemini_request(pages)["contents"][0]["parts"][1]
                self.assertEqual(sent.get("media_resolution", {}).get("level"), expected)
                self.assertEqual(sent["inline_data"]["mime_type"], "image/png")

    def test_the_kind_of_picture_is_named_to_both_providers(self) -> None:
        pages = self.pages(pdf(5), SAMEDEAL_MODEL_IMAGE="")
        self.assertEqual(gemini_request(pages)["contents"][0]["parts"][1]["inline_data"]["mime_type"], "image/jpeg")
        url = adaption_request(pages)["messages"][0]["content"][1]["image_url"]["url"]
        self.assertTrue(url.startswith("data:image/jpeg;base64,/9j/"))

    def test_a_long_contract_keeps_the_asked_detail(self) -> None:
        page = self.pages(pdf(5), SAMEDEAL_MODEL_IMAGE="png+ultra_high")[0]
        self.assertEqual((page.mime_type, page.ultra_high), ("image/jpeg", True))

    def test_a_small_picture_is_not_enlarged_only_to_be_shrunk_again(self) -> None:
        for size, setting, expected in (((1000, 700), "jpeg:80:1200", 1200), ((1000, 700), "", 1500)):
            with self.subTest(setting=setting), patch.dict(os.environ, {"SAMEDEAL_MODEL_IMAGE": setting}):
                _, width, _ = _prepare_model_image(picture(size), (setting or "png"))
                self.assertEqual(width, expected)
        _, width, height = _prepare_model_image(picture((100, 70_000)), "jpeg:80")
        self.assertLessEqual(height, MAX_SIDE_PIXELS)

    def test_a_mistyped_setting_is_refused(self) -> None:
        for value in ("webp", "jpeg", "jpeg:0", "jpeg:101", "jpeg:90:big", "png+high", "+ultra_high"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "SAMEDEAL_MODEL_IMAGE"):
                self.pages(pdf(1), SAMEDEAL_MODEL_IMAGE=value)


if __name__ == "__main__":
    unittest.main()
