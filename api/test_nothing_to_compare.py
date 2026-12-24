"""A file with nothing to compare must never come back as a normal-looking comparison."""

from __future__ import annotations

import io
import unittest
from unittest.mock import patch

from PIL import Image

from api import check_server
from api.check_server import MAX_TEXT_CHARS, CheckError, _run_check, _run_message_check
from api.formats import FACT_NAMES, RECRUITER_FACT_NAMES
from api.reading_service import CheckReaders


def reading(**found: str) -> dict:
    """A reading in which only the named terms were seen, each with the given status."""
    return {
        "language_hint": "en", "page_count": 1, "model_a": "fake:a", "model_b": "fake:b",
        "quality": {"needs_retake": False, "page_count": 1, "issues": []}, "notes": [],
        "facts": [
            {"fact": name, "status": found.get(name, "not_stated"), "value": None, "unit": None,
             "source_text": None, "page": None, "reading_a": None, "reading_b": None}
            for name in (*FACT_NAMES, *RECRUITER_FACT_NAMES)
        ],
    }


def picture() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1200, 1600), "white").save(buffer, "PNG")
    return buffer.getvalue()


class NothingToCompareTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[str] = []
        # The picture is only a stand-in: the readers here are fakes.
        quality = patch.object(check_server, "_offline_retake_issues", return_value=[])
        quality.start()
        self.addCleanup(quality.stop)

    def check(self, promise: dict, contract: dict, text: str = "Basic pay 1800 SAR a month") -> None:
        def read_promise(**_: object) -> dict:
            self.calls.append("promise")
            return promise

        def read_contract(_path: object) -> dict:
            self.calls.append("contract")
            return contract

        parts = {"contract_file": picture(), "promise_text": text.encode()}
        _run_check(parts, CheckReaders(read_promise, read_contract, invented=True))

    def refused(self, code: str, *args: object, **kwargs: object) -> None:
        with self.assertRaises(CheckError) as caught:
            self.check(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_a_contract_file_with_no_terms_is_refused(self) -> None:
        for name, contract in (("a cat, a blank page", reading()), ("a CV", reading(job_title="read")),
                               ("a recruiter's card", reading(job_title="read", recruiting_agent_name="read"))):
            with self.subTest(name):
                self.refused("not_a_contract", reading(basic_pay="read"), contract)

    def test_one_term_is_enough_even_one_the_readers_disagree_on(self) -> None:
        for status in ("read", "cannot_verify"):
            with self.subTest(status):
                self.check(reading(basic_pay="read"), reading(daily_hours=status))

    def test_a_promise_with_no_terms_is_refused_before_the_contract_is_read(self) -> None:
        self.refused("no_terms_in_promise", reading(), reading(basic_pay="read"), text="👍")
        self.assertEqual(self.calls, ["promise"])

    def test_a_promise_of_only_a_job_or_only_a_fee_is_compared(self) -> None:
        for promised in ({"job_title": "read"}, {"recruitment_fee_amount": "read"}):
            with self.subTest(promised):
                self.check(reading(**promised), reading(basic_pay="read"))

    def test_text_over_the_limit_is_refused_before_anything_is_read(self) -> None:
        self.refused("text_too_long", reading(), reading(), text="a" * (MAX_TEXT_CHARS + 1))
        self.assertEqual(self.calls, [])
        with self.assertRaises(CheckError) as caught:
            _run_message_check({"message_text": b"a" * (MAX_TEXT_CHARS + 1), "consent": b"false"})
        self.assertEqual(caught.exception.code, "text_too_long")

    def test_text_at_the_limit_is_taken(self) -> None:
        self.check(reading(basic_pay="read"), reading(basic_pay="read"), text="a" * MAX_TEXT_CHARS)


if __name__ == "__main__":
    unittest.main()
