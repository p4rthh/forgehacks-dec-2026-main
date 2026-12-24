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


def states_one_term(pages, mode, lang):
    """A reader that found something: a contract with no term at all is refused."""
    silent = says_nothing_is_stated(pages, mode, lang)
    return silent | {"probation_days": RawFactExtraction(fact="probation_days", status="cannot_verify")}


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
    def _post_check(self, readers: CheckReaders, body: bytes) -> tuple[int, dict]:
        with running(readers) as server:
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=30)
            try:
                connection.request("POST", "/api/checks", body=body, headers={"Content-Type": MULTIPART})
                response = connection.getresponse()
                return response.status, json.loads(response.read())
            finally:
                connection.close()

    def test_healthy_readers_return_200(self) -> None:
        promise = configured_readers(fake=True).promise
        body = multipart([("promise_text", b"Invented promise"), ("contract_file", image(size=(1200, 1600)))])
        pipeline = DocumentReaderPipeline(
            CallableAdapter(states_one_term, family="a", model_id="a"),
            CallableAdapter(states_one_term, family="b", model_id="b"),
        )
        status, reply = self._post_check(CheckReaders(promise, lambda path: pipeline.read(path).to_dict()), body)
        self.assertEqual(status, 200)
        self.assertIn("facts", reply)

    def test_one_or_both_failed_readers_fail_the_whole_check(self) -> None:
        promise = configured_readers(fake=True).promise
        body = multipart([("promise_text", b"Invented promise"), ("contract_file", image(size=(1200, 1600)))])
        for (label, (error, status, code)), mode in itertools.product(FAILURES.items(), ("a_only", "b_only", "both")):
            first = fails_with(error) if mode in ("a_only", "both") else says_nothing_is_stated
            second = fails_with(error) if mode in ("b_only", "both") else says_nothing_is_stated
            pipeline = DocumentReaderPipeline(
                CallableAdapter(first, family="a", model_id="a"),
                CallableAdapter(second, family="b", model_id="b"),
            )
            with self.subTest(label, mode=mode):
                got_status, reply = self._post_check(
                    CheckReaders(promise, lambda path: pipeline.read(path).to_dict()), body
                )
                self.assertEqual(got_status, status)
                self.assertEqual(reply, {"error": code})

    def test_failed_promise_reader_fails_the_whole_check(self) -> None:
        body = multipart([("promise_text", b"Invented promise"), ("contract_file", image(size=(1200, 1600)))])
        pipeline = DocumentReaderPipeline(
            CallableAdapter(says_nothing_is_stated, family="a", model_id="a"),
            CallableAdapter(says_nothing_is_stated, family="b", model_id="b"),
        )
        for label, (error, status, code) in FAILURES.items():
            def bad_promise(*, text=None, path=None, _err=error):
                raise _err

            with self.subTest(label):
                got_status, reply = self._post_check(
                    CheckReaders(bad_promise, lambda path: pipeline.read(path).to_dict()), body
                )
                self.assertEqual(got_status, status)
                self.assertEqual(reply, {"error": code})


if __name__ == "__main__":
    unittest.main()
