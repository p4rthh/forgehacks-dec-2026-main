"""A PDF that is slow to draw must not hold a check place (#19)."""

from http.client import HTTPConnection
import time
import unittest
from unittest.mock import patch

import pymupdf

from api import check_server
from api.limits import Limits
from api.reading_service import configured_readers
from api.test_check_server import MULTIPART, multipart, pdf, running


def slow_pdf() -> bytes:
    """About 1.5 KB that takes a minute or more to draw: one page painted 16,000 times."""
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((50, 50), "invented")
        document.update_stream(page.get_contents()[0], b"0 0 595 842 re f\n" * 16_000, compress=True)
        return document.tobytes()


class SlowPdfTests(unittest.TestCase):
    def test_a_slow_pdf_is_refused_and_frees_its_place(self) -> None:
        data = slow_pdf()
        self.assertLess(len(data), 5_000)
        with patch.object(check_server, "PDF_CHECK_SECONDS", 3):
            with running(configured_readers(fake=True), limits=Limits(concurrent_checks=1)) as server:
                for _ in range(2):  # the second would get service_busy if the first still held the place
                    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=60)
                    started = time.monotonic()
                    connection.request(
                        "POST", "/api/checks",
                        body=multipart([("promise_text", b"Invented promise"), ("contract_file", data)]),
                        headers={"Content-Type": MULTIPART},
                    )
                    response = connection.getresponse()
                    self.assertEqual(response.status, 422)
                    self.assertIn(b"pdf_too_slow", response.read())
                    self.assertLess(time.monotonic() - started, 30)
                    connection.close()

    def test_the_separate_process_reports_the_same_refusals(self) -> None:
        with self.assertRaises(check_server.CheckError) as raised:
            check_server._check_pdf(pdf(check_server.MAX_PDF_PAGES + 1), "contract")
        self.assertEqual(raised.exception.code, "too_many_pages")
        with self.assertRaises(check_server.CheckError) as raised:
            check_server._check_pdf(b"%PDF-1.7 not really", "contract")
        self.assertEqual(raised.exception.code, "invalid_pdf")


if __name__ == "__main__":
    unittest.main()
