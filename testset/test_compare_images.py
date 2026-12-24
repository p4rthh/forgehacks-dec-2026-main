"""The picture comparison command, run with fake readers: nothing is sent."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from api.reading_service import PRIMARY_READERS
from reader.adapters import RawFactExtraction
from reader.schema import FACT_NAMES
from testset import compare_images


class FakeReader:
    """Answers "not stated" for everything and keeps what it was given."""

    def __init__(self, name: str) -> None:
        self.family, self.model_id = name.split(":", 1)
        self.sent: list[list] = []
        self.last_call_meta = None

    def read_document(self, pages, mode, language_hint="ar", document_kind="contract"):
        self.sent.append(pages)
        self.last_call_meta = {"elapsed_s": 1.0, "usage": {"prompt_tokens": 100, "completion_tokens": 10}}
        return {name: RawFactExtraction(fact=name, status="not_stated") for name in FACT_NAMES}


def run(*arguments: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = compare_images.main(list(arguments))
    return code, out.getvalue()


class CompareImagesTests(unittest.TestCase):
    def test_without_live_nothing_is_built_or_sent(self) -> None:
        with patch.object(compare_images, "build_readers", side_effect=AssertionError("built")):
            code, said = run()
        self.assertEqual(code, 0)
        self.assertIn("Nothing was sent", said)
        self.assertIn(f"{PRIMARY_READERS[0].name} 63", said)
        self.assertIn(f"{PRIMARY_READERS[1].name} 43", said)

    def test_a_wrong_setting_is_refused_before_anything_is_sent(self) -> None:
        for value in ("jpg:85:1600", "jpeg:85:1600+ultra_high", "jpeg:5"):
            with self.subTest(value), patch.object(compare_images, "build_readers") as build, \
                    patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
                run("--live", "--out", "unused", "--smaller", value)
            build.assert_not_called()

    def test_another_smaller_setting_does_not_reuse_readings(self) -> None:
        readers = {slot: FakeReader(model.name) for slot, model in zip(("reading_a", "reading_b"), PRIMARY_READERS)}
        with tempfile.TemporaryDirectory() as folder, patch.object(compare_images, "CASES", ["H01"]), \
                patch.object(compare_images, "build_readers", return_value=readers):
            run("--live", "--out", folder, "--pause", "0")
            before = len(readers["reading_a"].sent)
            run("--live", "--out", folder, "--pause", "0", "--smaller", "jpeg:70:1200")
        # The two arms that use the new setting are sent; today's is not; then the three probes.
        self.assertEqual(len(readers["reading_a"].sent) - before, 2 + 3)

    def test_a_run_sends_each_setting_and_writes_a_report(self) -> None:
        readers = {slot: FakeReader(model.name) for slot, model in zip(("reading_a", "reading_b"), PRIMARY_READERS)}
        with tempfile.TemporaryDirectory() as folder, patch.object(compare_images, "CASES", ["H01", "H02"]), \
                patch.object(compare_images, "build_readers", return_value=readers), \
                patch.dict(os.environ, {"SAMEDEAL_MODEL_IMAGE": "jpeg:50:900"}):
            code, said = run("--live", "--out", folder, "--pause", "0")
            report = json.loads((Path(folder) / "report.json").read_text(encoding="utf-8"))
            sent_first = len(readers["reading_a"].sent)
            # A second run finds the cases saved and sends only the probes again.
            run("--live", "--out", folder, "--pause", "0")
            self.assertEqual(os.environ["SAMEDEAL_MODEL_IMAGE"], "jpeg:50:900")
        self.assertEqual(code, 0, said)

        # Two cases in each of three settings, then 10 pages, 20 pages and the CV.
        first = readers["reading_a"].sent[:sent_first]
        self.assertEqual((sent_first, len(first)), (9, 9))
        self.assertEqual([(pages[0].mime_type, pages[0].ultra_high) for pages in first[:6:2]],
                         [("image/png", False), ("image/jpeg", False), ("image/jpeg", True)])
        self.assertLess(max(first[2][0].width, first[2][0].height), max(first[0][0].width, first[0][0].height))
        # The long contracts go as the service sends them today, whatever the environment says.
        self.assertEqual([(len(pages), pages[0].mime_type) for pages in first[6:]],
                         [(10, "image/jpeg"), (20, "image/jpeg"), (1, "image/png")])
        self.assertEqual(len(readers["reading_a"].sent), sent_first + 3)
        self.assertEqual(len(readers["reading_b"].sent), 4 + 3 + 3)

        self.assertEqual([row["arm"] for row in report["arms"]], ["today", "smaller", "smaller_ultra"])
        for row in report["arms"]:
            self.assertEqual((row["cases"], row["not_scored"]), (2, []))
            self.assertEqual(row["facts"], 2 * len(FACT_NAMES))
            # Both readers' tokens, also where only one was sent again.
            self.assertEqual((row["tokens_in"], row["tokens_out"]), (400, 40))
        self.assertEqual(report["20_pages"][0]["pages"], 20)


if __name__ == "__main__":
    unittest.main()
