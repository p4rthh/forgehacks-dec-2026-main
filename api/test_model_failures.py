"""A model that fails gives an error, never a result that says a term is missing (#19)."""

import http.client
from http.client import HTTPConnection
import itertools
import json
import unittest
import urllib.error

from api.reading_service import CheckReaders, configured_readers
from api.test_check_server import MULTIPART, image, multipart, running
from reader.adapters import CallableAdapter
from reader.pipeline import DocumentReaderPipeline
from reader.schema import FACT_NAMES, RawFactExtraction


def says_nothing_is_stated(pages, mode, lang):
    return {name: RawFactExtraction(fact=name, status="not_stated") for name in FACT_NAMES}


def fails_with(error):
    def read(pages, mode, lang):
        raise error

    return read


FAILURES = {
    "rate limited": (urllib.error.HTTPError("https://example.invalid", 429, "Too Many", {}, None), 502, "reader_failed"),
    "unavailable": (urllib.error.HTTPError("https://example.invalid", 503, "Down", {}, None), 502, "reader_failed"),
    "socket timeout": (TimeoutError(), 504, "timeout"),
    "connect timeout": (urllib.error.URLError(TimeoutError()), 504, "timeout"),
    "cut-off body": (http.client.IncompleteRead(b"{"), 502, "reader_failed"),
    "unusable reply": (ValueError("Model response contained no valid JSON facts object"), 502, "reader_failed"),
}


class ModelFailureTests(unittest.TestCase):
    def test_one_or_both_failed_readers_fail_the_whole_check(self) -> None:
        promise = configured_readers(fake=True).promise
        body = multipart([("promise_text", b"Invented promise"), ("contract_file", image(size=(1200, 1600)))])
        for (label, (error, status, code)), both_down in itertools.product(FAILURES.items(), (False, True)):
            first = fails_with(error) if both_down else says_nothing_is_stated
            pipeline = DocumentReaderPipeline(
                CallableAdapter(first, family="a", model_id="a"),
                CallableAdapter(fails_with(error), family="b", model_id="b"),
            )
            with self.subTest(label, both_down=both_down), running(CheckReaders(promise, pipeline.read)) as server:
                connection = HTTPConnection("127.0.0.1", server.server_port, timeout=30)
                try:
                    connection.request("POST", "/api/checks", body=body, headers={"Content-Type": MULTIPART})
                    response = connection.getresponse()
                    reply = json.loads(response.read())
                finally:
                    connection.close()
                self.assertEqual(response.status, status)
                self.assertEqual(reply, {"error": code})


if __name__ == "__main__":
    unittest.main()
