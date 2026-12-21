"""A PDF that stopped partway is refused, not read with blank pages (#19)."""

import unittest

import pymupdf

from api.check_server import CheckError, _validate_pdf


def three_pages() -> bytes:
    with pymupdf.open() as document:
        for number in range(1, 4):
            document.new_page().insert_text((50, 50), f"invented page {number}")
        return document.tobytes()


class CutOffPdfTests(unittest.TestCase):
    def test_a_whole_file_passes(self) -> None:
        _validate_pdf(three_pages())
        _validate_pdf(three_pages() + b"\n\n")

    def test_a_file_cut_anywhere_is_refused(self) -> None:
        data = three_pages()
        for share in (0.3, 0.6, 0.85, 0.97):
            with self.subTest(share=share), self.assertRaises(CheckError) as raised:
                _validate_pdf(data[: int(len(data) * share)])
            self.assertEqual(raised.exception.code, "invalid_pdf")


if __name__ == "__main__":
    unittest.main()
