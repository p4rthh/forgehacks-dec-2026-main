"""Offline checks of the test set, the training rows and the scorer. No network call."""

import collections
import json
import unittest
from unittest import mock

from warning_model.check import apply_check, find_quote
from warning_model.labels import LABELS
from warning_model.models import Passing, RateLimited, chat_completions, gemini, paced, patient
from warning_model.run import TEST_SET, answer_item, load_jsonl, sample
from warning_model.score import _overlap, report, score
from warning_model.train.build import as_jsonl, build
from warning_model.train.overlap import TRAIN_SET, report as overlap_report, runs, too_close

LANGUAGES = ("en", "hi", "hinglish", "ar")


class TestSetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = load_jsonl(TEST_SET)

    def test_size_languages_and_share_without_a_sign(self):
        self.assertGreaterEqual(len(self.items), 200)
        self.assertEqual(len({item["id"] for item in self.items}), len(self.items))
        self.assertEqual(len({item["text"] for item in self.items}), len(self.items))
        self.assertEqual(set(collections.Counter(item["lang"] for item in self.items)), set(LANGUAGES))
        clear = sum(not item["signs"] for item in self.items)
        self.assertGreaterEqual(clear / len(self.items), 0.4)

    def test_every_sign_quotes_its_own_text(self):
        for item in self.items:
            answer = json.dumps({"signs": item["signs"]}, ensure_ascii=False)
            self.assertEqual(apply_check(answer, item["text"])["dropped"], 0, item["id"])

    def test_blind_label_record_matches_the_test_set(self):
        record = {row["id"]: row for row in load_jsonl(TEST_SET.parent / "blind_labels.jsonl")}
        self.assertEqual(set(record), {item["id"] for item in self.items})
        for item in self.items:
            row = record[item["id"]]
            self.assertEqual(row["final"], sorted(sign["label"] for sign in item["signs"]), item["id"])
            if row["final"] != row["gemini"]:
                self.assertEqual(item["id"], "hinglish-067")

    def test_hindi_is_marked_for_review(self):
        for item in self.items:
            if item["lang"] in ("hi", "hinglish"):
                self.assertEqual(item.get("review"), "REVIEW", item["id"])

    def test_the_shared_sample_is_fixed_balanced_and_has_hard_items(self):
        with self.assertRaises(ValueError):
            sample(self.items, 3)
        picked = sample(self.items, 120)
        self.assertEqual(picked, sample(self.items, 120))
        self.assertEqual(collections.Counter(item["lang"] for item in picked), {lang: 30 for lang in LANGUAGES})
        hard = [item for item in picked if item["tier"] == "hard"]
        self.assertEqual(len(hard), 40)
        self.assertEqual(sum(not item["signs"] for item in hard), 20)
        self.assertTrue(0.4 <= sum(not item["signs"] for item in picked) / 120 <= 0.5)


class TrainingRowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load_jsonl(TRAIN_SET)

    def test_the_file_is_what_build_writes(self):
        self.assertEqual(TRAIN_SET.read_text(encoding="utf-8"), as_jsonl(build()[0]))

    def test_size_and_balance(self):
        self.assertTrue(1500 <= len(self.rows) <= 3000)
        for lang in LANGUAGES:
            rows = [row for row in self.rows if row["lang"] == lang]
            self.assertGreater(len(rows), 500)
            self.assertTrue(0.3 < sum(not row["signs"] for row in rows) / len(rows) < 0.45)
            for label in LABELS:
                self.assertGreater(sum(any(s["label"] == label for s in row["signs"]) for row in rows), 40)

    def test_each_completion_passes_the_code_check(self):
        for row in self.rows:
            checked = apply_check(row["completion"], row["text"])
            self.assertEqual((checked["state"], checked["dropped"]), ("checked", 0), row["text"])
            self.assertEqual(checked["signs"], row["signs"])
            self.assertIn(row["text"], row["prompt"])
            for sign in row["signs"]:
                self.assertIsNotNone(find_quote(sign["quote"], row["text"]))

    def test_no_row_repeats_or_nearly_repeats_a_test_item(self):
        found = overlap_report([row["text"] for row in self.rows], [item["text"] for item in load_jsonl(TEST_SET)])
        self.assertEqual((found["exact"], found["near"]), (0, 0))

    def test_likeness_catches_a_reused_sentence(self):
        sentence = "The employer keeps the passport."
        self.assertTrue(too_close(runs(sentence), runs("the employer keeps the passport")))
        self.assertTrue(too_close(runs(sentence), runs("Clause 9: The employer keeps the passport. Salary is monthly.")))
        self.assertFalse(too_close(runs(sentence), runs("Weekly rest is on Friday.")))


class ScoringTest(unittest.TestCase):
    ITEMS = [
        {"id": "a", "lang": "en", "text": "Passport stays here.",
         "signs": [{"label": "retention_of_identity_documents", "quote": "Passport stays here"}]},
        {"id": "b", "lang": "en", "text": "No fee is charged.", "signs": [], "tier": "hard"},
        {"id": "c", "lang": "ar", "text": "سكن مجاني للعمال", "signs": []},
    ]

    def test_a_quote_that_appears_twice_still_counts_where_it_overlaps(self):
        text = "You must pay the fee. If you do not pay the fee, you are fined."
        self.assertTrue(_overlap("not pay the fee", "pay the fee", text))
        self.assertFalse(_overlap("You must", "you are fined", text))

    def test_misses_false_alarms_and_unanswered_items_are_counted_apart(self):
        rows = [
            {"id": "a", "answer": '{"signs": []}'},
            {"id": "b", "answer": '{"signs": [{"label": "debt_bondage", "quote": "No fee"}]}'},
            {"id": "c", "answer": None},
        ]
        result = score(self.ITEMS, rows)
        self.assertEqual(result["total"]["answered"], 2)
        self.assertEqual(result["total"]["no_sign_flagged"], 1)
        self.assertEqual(result["labels"]["retention_of_identity_documents"]["missed"], 1)
        self.assertEqual(result["labels"]["debt_bondage"]["false"], 1)
        self.assertEqual(result["tiers"]["hard"]["no_sign_flagged"], 1)
        self.assertEqual(result["languages"]["ar"]["no_sign"], 0)
        self.assertIn("| Items answered | 2/3 (67%) |", report({"fake": result}))

    def test_a_failed_call_is_saved_without_an_answer(self):
        def limited(prompt):
            raise RateLimited("HTTP 429")

        row = answer_item(self.ITEMS[0], limited, str)
        self.assertEqual((row["answer"], row["error"]), (None, "HTTP 429"))

    def test_batch_runs_wait_sixty_seconds_after_a_rate_limit(self):
        waits, calls = [], []

        def once_limited(prompt):
            calls.append(prompt)
            if len(calls) == 1:
                raise RateLimited("HTTP 429")
            return "ok"

        self.assertEqual(patient(once_limited, sleep=waits.append)("p"), "ok")
        self.assertEqual(waits, [60])

    def test_a_permanent_failure_is_not_retried(self):
        calls = []

        def refused(prompt):
            calls.append(prompt)
            raise RuntimeError("HTTP 401")

        with self.assertRaises(RuntimeError):
            patient(refused, sleep=self.fail)("p")
        self.assertEqual(calls, ["p"])

    def test_a_blocked_or_cut_off_reply_is_not_asked_again(self):
        for payload in (
            {"promptFeedback": {"blockReason": "SAFETY"}},
            {"candidates": [{"finishReason": "MAX_TOKENS"}]},
        ):
            with mock.patch("warning_model.models._post", return_value=payload):
                with mock.patch("warning_model.models.get_backend_api_key", return_value="fake"):
                    with self.assertRaises(RuntimeError) as caught:
                        gemini("m")("p")
            self.assertNotIsInstance(caught.exception, Passing)

    def test_a_cut_off_reply_is_not_an_answer(self):
        payload = {"choices": [{"finish_reason": "length", "message": {"content": '{"signs": []}'}}]}
        with mock.patch("warning_model.models._post", return_value=payload):
            with self.assertRaises(RuntimeError):
                chat_completions("m", "http://127.0.0.1:1/v1", api_key_env=None)("p")

    def test_paced_calls_keep_to_the_rate(self):
        now, waits = [100.0], []

        def sleep(seconds):
            waits.append(seconds)
            now[0] += seconds

        call = paced(str.upper, 10, sleep=sleep, clock=lambda: now[0])
        self.assertEqual([call("a"), call("b"), call("c")], ["A", "B", "C"])
        self.assertEqual(waits, [6.0, 6.0])


if __name__ == "__main__":
    unittest.main()
