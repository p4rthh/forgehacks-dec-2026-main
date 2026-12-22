"""A PDF that stopped partway is refused, not read with blank pages (#19)."""

from http import HTTPStatus
from pathlib import Path
import tempfile
import unittest

import pymupdf

from api.check_server import CheckError, _validate_pdf


def three_pages() -> bytes:
    with pymupdf.open() as document:
        for number in range(1, 4):
            document.new_page().insert_text((50, 50), f"invented page {number}")
        return document.tobytes()


def incremental_update() -> tuple[bytes, int]:
    """Return a PDF with an incremental revision and the byte offset of the first %%EOF."""
    base = three_pages()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "contract.pdf"
        path.write_bytes(base)
        with pymupdf.open(path) as document:
            document.new_page().insert_text((50, 50), "invented page 4")
            document.save(path, incremental=True, encryption=pymupdf.PDF_ENCRYPT_KEEP)
        return path.read_bytes(), len(base)


def two_pages(**save) -> tuple[bytes, int]:
    """Return a two-page PDF and the object number of the second page's text."""
    with pymupdf.open() as document:
        for number in (1, 2):
            document.new_page().insert_text((50, 700), f"invented page {number} " * 3)
        return document.tobytes(**save), document[1].get_contents()[0]


def object_span(data: bytes, number: int) -> tuple[int, int]:
    start = data.index(b"%d 0 obj" % number)
    return start, data.index(b"endobj", start) + len(b"endobj")


# Two pages, no cross-reference table, the second page's text missing, and a stray end marker.
STOPPED_AT_AN_INNER_MARKER = (
    b"%PDF-1.4\n"
    b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 5 0 R >> endobj\n"
    b"4 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 6 0 R >> endobj\n"
    b"5 0 obj << /Length 43 >> stream\nBT /F1 12 Tf 50 700 Td (Page 1 text) Tj ET\nendstream endobj\n"
    b"% embedded PDF trailer\n%%EOF\n"
)


class CutOffPdfTests(unittest.TestCase):
    def refused(self, contents: bytes) -> None:
        with self.assertRaises(CheckError) as raised:
            _validate_pdf(contents)
        self.assertEqual(raised.exception.code, "invalid_pdf")

    def test_a_file_that_stopped_at_an_inner_marker_is_refused(self) -> None:
        self.refused(STOPPED_AT_AN_INNER_MARKER)

    def test_damage_in_the_middle_is_refused_though_the_end_is_intact(self) -> None:
        data, number = two_pages()
        _validate_pdf(data)
        start, end = object_span(data, number)
        for label, damaged in (
            ("page text dropped", data[:start] + data[end:]),
            ("page text blanked", data[:start] + b" " * (end - start) + data[end:]),
            ("wrong table offset", data.replace(b"startxref\n", b"startxref\n9999999", 1)),
        ):
            with self.subTest(label):
                self.assertTrue(damaged.rstrip().endswith(b"%%EOF"))
                self.refused(damaged)

    def test_a_garbled_compressed_page_is_refused(self) -> None:
        data, number = two_pages(deflate=True)
        _validate_pdf(data)
        start, _ = object_span(data, number)
        body = data.index(b"stream", start) + len(b"stream\n")
        stop = data.index(b"endstream", start) - 1
        self.refused(data[:body] + b"\x55" * (stop - body) + data[stop:])

    def test_a_whole_file_passes(self) -> None:
        data = three_pages()
        _validate_pdf(data)
        _validate_pdf(data + b"\n\n")
        _validate_pdf(data + b"\x00" * 2048 + b"\r\n")

    def test_a_file_cut_anywhere_is_refused(self) -> None:
        data = three_pages()
        for share in (0.3, 0.6, 0.85, 0.97):
            with self.subTest(share=share):
                with self.assertRaises(CheckError) as raised:
                    _validate_pdf(data[: int(len(data) * share)])
                self.assertEqual(raised.exception.code, "invalid_pdf")
                self.assertEqual(raised.exception.status, HTTPStatus.UNPROCESSABLE_ENTITY)

    def test_a_truncated_incremental_update_is_refused(self) -> None:
        updated, first_len = incremental_update()
        # Cut within 1,024 bytes after the earlier revision's %%EOF so the tail still contains it.
        cut = min(len(updated) - 10, first_len + 200)
        self.assertIn(b"%%EOF", updated[:cut][-1024:])
        with self.assertRaises(CheckError) as raised:
            _validate_pdf(updated[:cut])
        self.assertEqual(raised.exception.code, "invalid_pdf")
        self.assertEqual(raised.exception.status, HTTPStatus.UNPROCESSABLE_ENTITY)

    def test_a_whole_incremental_update_passes(self) -> None:
        updated, _ = incremental_update()
        _validate_pdf(updated)

    def test_eof_marker_must_follow_whitespace(self) -> None:
        with self.assertRaises(CheckError) as raised:
            _validate_pdf(three_pages().rstrip() + b"x%%EOF\n")
        self.assertEqual(raised.exception.code, "invalid_pdf")
        self.assertEqual(raised.exception.status, HTTPStatus.UNPROCESSABLE_ENTITY)


if __name__ == "__main__":
    unittest.main()
