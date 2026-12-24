"""The picture comparison command, run with fake readers: nothing is sent."""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import threading
import time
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

    def test_one_cap_covers_the_whole_run_and_stops_both_readers(self) -> None:
        readers = {slot: FakeReader(model.name) for slot, model in zip(("reading_a", "reading_b"), PRIMARY_READERS)}
        each = (100 * 0.30 + 10 * 1.20) / 1e6  # what one fake Adaption call costs
        with tempfile.TemporaryDirectory() as folder, patch.object(compare_images, "CASES", ["H01", "H02"]), \
                patch.object(compare_images, "build_readers", return_value=readers):
            # Three calls reach the cap, in the second arm: not three for each arm.
            code, said = run("--live", "--out", folder, "--pause", "0", "--max-credits", str(2.5 * each))
            report = json.loads((Path(folder) / "report.json").read_text(encoding="utf-8"))
            sent, gemini_sent = len(readers["reading_b"].sent), len(readers["reading_a"].sent)
            again, _ = run("--live", "--out", folder, "--pause", "0", "--max-credits", str(2.5 * each))
            sent_again, gemini_again = len(readers["reading_b"].sent), len(readers["reading_a"].sent)
            # A higher cap finishes: the one case left, then the three probes.
            finished, _ = run("--live", "--out", folder, "--pause", "0")
        self.assertEqual((code, again, finished), (2, 2, 0), said)
        self.assertIn("STOPPED at the credit cap", said)
        self.assertEqual((sent, sent_again, len(readers["reading_b"].sent)), (3, 3, 4 + 3))
        # Gemini costs no credits and still sends nothing once the cap is reached, not even its probes.
        self.assertEqual(gemini_again, gemini_sent)
        self.assertTrue(report["stopped_at_cap"])
        self.assertAlmostEqual(report["adaption_credits"], 3 * each, places=6)

    def test_a_cap_already_spent_lets_neither_reader_send_anything(self) -> None:
        readers = {slot: FakeReader(model.name) for slot, model in zip(("reading_a", "reading_b"), PRIMARY_READERS)}
        with tempfile.TemporaryDirectory() as folder, patch.object(compare_images, "CASES", ["H01"]), \
                patch.object(compare_images, "build_readers", return_value=readers):
            (Path(folder) / compare_images.SPENT_FILE).write_text('{"credits": 1.0}', encoding="utf-8")
            code, said = run("--live", "--out", folder, "--pause", "0")
        self.assertEqual(code, 2, said)
        self.assertEqual([len(reader.sent) for reader in readers.values()], [0, 0])

    def test_probes_count_towards_the_cap_and_so_does_a_call_that_failed(self) -> None:
        class Failing(FakeReader):
            def read_document(self, pages, mode, language_hint="ar"):
                self.sent.append(pages)
                raise TimeoutError("no answer")

        readers = {"reading_a": FakeReader(PRIMARY_READERS[0].name), "reading_b": Failing(PRIMARY_READERS[1].name)}
        with tempfile.TemporaryDirectory() as folder, patch.object(compare_images, "CASES", []), \
                patch.object(compare_images, "arms", return_value=[]), \
                patch.object(compare_images, "build_readers", return_value=readers):
            code, said = run("--live", "--out", folder, "--pause", "0", "--max-credits", "0.001")
            report = json.loads((Path(folder) / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(code, 2, said)
        # The first probe reports no tokens, is charged as assumed, and uses up this cap.
        self.assertEqual(len(readers["reading_b"].sent), 1)
        self.assertGreater(report["adaption_credits"], 0.001)

    def test_the_plan_names_the_cap(self) -> None:
        with patch.object(compare_images, "build_readers", side_effect=AssertionError("built")):
            self.assertIn("at 0.300 Adaption credits", run()[1])
            self.assertIn("at 0.050 Adaption credits", run("--max-credits", "0.05")[1])

    def test_the_providers_are_called_side_by_side_and_each_is_paced(self) -> None:
        meet = threading.Barrier(2, timeout=20)
        starts: dict[str, list[float]] = {}

        class Meeting(FakeReader):
            def read_document(self, pages, mode, language_hint="ar"):
                times = starts.setdefault(self.family, [])
                times.append(time.monotonic())
                if len(times) == 1:
                    meet.wait()  # passes only if the other provider is being called at the same time
                return super().read_document(pages, mode, language_hint)

        readers = {slot: Meeting(model.name) for slot, model in zip(("reading_a", "reading_b"), PRIMARY_READERS)}
        with tempfile.TemporaryDirectory() as folder, patch.object(compare_images, "CASES", ["H01"]), \
                patch.object(compare_images, "build_readers", return_value=readers):
            code, said = run("--live", "--out", folder, "--pause", "0.3")
        self.assertEqual(code, 0, said)
        self.assertFalse(meet.broken, "the providers were called one after the other")
        self.assertEqual(sorted(map(len, starts.values())), [5, 6])
        for times in starts.values():
            self.assertGreaterEqual(min(later - earlier for earlier, later in zip(times, times[1:])), 0.29)

    def test_a_crash_or_an_unsaved_figure_ends_the_run_for_both_readers(self) -> None:
        class Crash(BaseException):
            pass

        class Crashing(FakeReader):
            def read_document(self, pages, mode, language_hint="ar"):
                self.sent.append(pages)
                raise Crash

        unsaved = patch.object(compare_images.Budget, "save", side_effect=OSError("disk full"))
        for expected, other, spend in ((Crash, Crashing, None), (compare_images.SpendNotSaved, FakeReader, unsaved)):
            readers = {"reading_a": FakeReader(PRIMARY_READERS[0].name), "reading_b": other(PRIMARY_READERS[1].name)}
            with self.subTest(expected.__name__), tempfile.TemporaryDirectory() as folder, \
                    patch.object(compare_images, "CASES", ["H01", "H02"]), \
                    patch.object(compare_images, "build_readers", return_value=readers), \
                    (spend or contextlib.nullcontext()):
                with self.assertRaises(expected):
                    run("--live", "--out", folder, "--pause", "2")
                self.assertEqual(len(readers["reading_b"].sent), 1)
                self.assertLessEqual(len(readers["reading_a"].sent), 2)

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
