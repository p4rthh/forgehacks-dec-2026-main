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


class CutOffPdfTests(unittest.TestCase):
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
