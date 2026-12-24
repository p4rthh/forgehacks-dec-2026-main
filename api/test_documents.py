"""The document files people bring: PDFs with a lock or stray bytes, a promise as a PDF, office files."""

from __future__ import annotations

import io
import unittest
import zipfile
from unittest.mock import patch

import pymupdf

from api import check_server
from api.check_server import CheckError, _run_check, _run_message_check, _upload
from api.formats import FACT_NAMES
from api.reading_service import CheckReaders


def pdf(pages: int = 2, **save: object) -> bytes:
    with pymupdf.open() as document:
        for number in range(1, pages + 1):
            page = document.new_page()
            for line in range(30):
                page.insert_text((60, 70 + 24 * line), f"Clause {number}.{line} Basic salary AED 1200 per month.")
        return document.tobytes(**save)


def zipped(*names: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.writestr(name, "Basic salary AED 1200" * 20)
    return buffer.getvalue()


def as_contract(contents: bytes):
    return _upload(contents, allow_pdf=True, document="contract")


class PdfTests(unittest.TestCase):
    def refused(self, contents: bytes, code: str) -> None:
        with self.assertRaises(CheckError) as caught:
            as_contract(contents)
        self.assertEqual(caught.exception.code, code)

    def test_a_locked_pdf_says_it_is_locked(self) -> None:
        locked = pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
        self.refused(locked, "password_protected_pdf")

    def test_a_pdf_that_opens_without_its_password_is_read(self) -> None:
        # Only printing or copying is restricted, as on many contracts from a company.
        as_contract(pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="y"))

    def test_stray_bytes_around_a_good_pdf_are_left_out(self) -> None:
        good = pdf()
        for name, contents in (
            ("a byte mark", b"\xef\xbb\xbf" + good),
            ("empty lines", b"\r\n\r\n" + good),
            ("a mail header", b"Content-Type: application/pdf\r\n\r\n" + good),
            ("a note after the end", good + b"<!-- added by a mail gateway -->\n"),
            ("padding after the end", good + b"\0" * 600),
            ("a note that says object", good + b"<!-- scanned object, objective met -->\n"),
            ("as much in front as is looked past", b"x" * 1023 + b"\n" + good),
        ):
            with self.subTest(name):
                upload = as_contract(contents)
                self.assertEqual(upload.extension, ".pdf")
                self.assertTrue(upload.contents.startswith(b"%PDF-"))
                self.assertEqual(upload.contents.rstrip(), good.rstrip())

    def test_a_damaged_or_broken_off_pdf_is_still_refused(self) -> None:
        good = pdf(4)
        for name, contents in (
            ("cut short", good[: len(good) * 2 // 3]),
            ("cut short, then padding", good[: len(good) * 2 // 3] + b"\n<!-- end -->\n"),
            ("an update that broke off", good + b"\n50 0 obj\n<< /Type /Page"),
            ("an update laid out over lines", good + b"\n50 0\nobj\n<< /Type /Page >>\nendobj\n"),
            ("an update with a tab", good + b"\n50 0\tobj\n<<"),
            ("only the end of an update", good + b"\ntrailer\n<< /Size 60 /Root 1 0 R >>\n"),
            ("a lot after the end", good + b"x" * 5000),
        ):
            with self.subTest(name):
                self.refused(contents, "invalid_pdf")

    def test_a_picture_that_mentions_a_pdf_stays_a_picture(self) -> None:
        self.assertIsNone(check_server._pdf_without_stray_bytes(b"\xff\xd8\xff\xfe\x00\x10%PDF-1.7 comment"))
        self.assertIsNone(check_server._pdf_without_stray_bytes(b"x" * 2000 + b"%PDF-1.7"))


class OfficeFileTests(unittest.TestCase):
    FILES = {
        "docx": zipped("[Content_Types].xml", "word/document.xml"),
        "xlsx": zipped("xl/workbook.xml"),
        "odt": b"PK\x03\x04" + b"\0" * 26 + b"mimetypeapplication/vnd.oasis.opendocument.text",
        "old Word": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 512,
        "rich text": b"{\\rtf1 Basic salary AED 1200}",
    }

    def test_office_files_are_told_to_become_pdfs(self) -> None:
        for name, contents in self.FILES.items():
            for document, allow_pdf in (("contract", True), ("promise", True), ("message", False)):
                with self.subTest(name=name, document=document), self.assertRaises(CheckError) as caught:
                    _upload(contents, allow_pdf=allow_pdf, document=document)
                self.assertEqual((caught.exception.code, int(caught.exception.status)), ("office_file", 415))

    def test_a_pdf_kept_inside_an_office_file_is_not_taken_out(self) -> None:
        for start in (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 504, b"{\\rtf1 see "):
            with self.subTest(start[:5]), self.assertRaises(CheckError) as caught:
                as_contract(start + pdf())
            self.assertEqual(caught.exception.code, "office_file")

    def test_any_other_zip_is_just_not_accepted(self) -> None:
        with self.assertRaises(CheckError) as caught:
            as_contract(zipped("holiday.txt"))
        self.assertEqual(caught.exception.code, "unsupported_file_type")


class PdfPromiseTests(unittest.TestCase):
    def test_a_promise_can_be_a_pdf(self) -> None:
        seen = {}

        def reading() -> dict:
            return {
                "language_hint": "en", "page_count": 1, "model_a": "fake:a", "model_b": "fake:b",
                "quality": {"needs_retake": False, "page_count": 1, "issues": []}, "notes": [],
                "facts": [
                    {"fact": name, "status": "cannot_verify", "value": None, "unit": None,
                     "source_text": None, "page": None, "reading_a": None, "reading_b": None}
                    for name in FACT_NAMES
                ],
            }

        def read_promise(path=None, text=None) -> dict:
            seen["promise"] = (path.suffix, path.read_bytes()[:5])
            return reading()

        with patch.object(check_server, "check_readings", return_value={}):
            _run_check(
                {"promise_file": pdf(1), "contract_file": pdf(2)},
                CheckReaders(read_promise, lambda _path: reading(), invented=True),
            )
        self.assertEqual(seen["promise"], (".pdf", b"%PDF-"))

    def test_the_message_check_still_takes_no_pdf(self) -> None:
        with self.assertRaises(CheckError) as caught:
            _run_message_check({"message_file": pdf(1), "consent": b"false"})
        self.assertEqual(caught.exception.code, "unsupported_file_type")


if __name__ == "__main__":
    unittest.main()
