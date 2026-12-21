"""Offline tests with a fake model. No network call."""

import json
import unittest

from warning_model.check import apply_check, build_prompt, check_text, find_quote
from warning_model.labels import DEFINITIONS, LABELS, SOURCES

TEXT = "Your passport will stay with our office.\nDuty is 14 hours."


def reply(*signs):
    return json.dumps({"signs": [{"label": label, "quote": quote} for label, quote in signs]})


class CheckTest(unittest.TestCase):
    def test_every_label_has_a_source_and_a_definition(self):
        self.assertEqual(set(DEFINITIONS), set(LABELS))
        for label in LABELS:
            self.assertTrue(SOURCES[label]["url"].startswith("https://www.ilo.org/"))

    def test_keeps_a_sign_whose_words_are_in_the_text(self):
        result = apply_check(reply(("excessive_overtime", "14 hours")), TEXT)
        self.assertEqual(result, {
            "state": "checked", "dropped": 0,
            "signs": [{"label": "excessive_overtime", "quote": "14 hours"}],
        })

    def test_drops_words_the_text_does_not_hold(self):
        for quote in ("we keep your passport", "your Passport", "Duty is 12 hours"):
            result = apply_check(reply(("retention_of_identity_documents", quote)), TEXT)
            self.assertEqual((result["signs"], result["dropped"]), ([], 1), quote)

    def test_drops_one_word_quotes_unknown_labels_and_bad_entries(self):
        answer = json.dumps({"signs": [
            {"label": "excessive_overtime", "quote": "hours"},
            {"label": "scam", "quote": "14 hours"},
            {"label": ["isolation"], "quote": "14 hours"},
            {"label": "isolation", "quote": None},
            "isolation",
        ]})
        result = apply_check(answer, TEXT)
        self.assertEqual((result["signs"], result["dropped"]), ([], 5))

    def test_quote_may_differ_only_in_spacing_and_comes_back_as_written(self):
        self.assertEqual(find_quote("our office. Duty  is", TEXT), "our office.\nDuty is")

    def test_hindi_and_arabic_quotes(self):
        self.assertEqual(find_quote("पासपोर्ट जमा", "आपका पासपोर्ट जमा होगा।"), "पासपोर्ट जमा")
        self.assertEqual(find_quote("جواز السفر", "نأخذ منك جواز السفر"), "جواز السفر")

    def test_a_reply_without_a_signs_list_is_unavailable_not_clear(self):
        for answer in ("", "No signs.", '{"signs": "none"}', '{"error": "busy"}'):
            self.assertEqual(apply_check(answer, TEXT)["state"], "unavailable", answer)

    def test_reads_json_inside_prose_and_fences(self):
        answer = "Here:\n```json\n" + reply(("excessive_overtime", "14 hours")) + "\n```"
        self.assertEqual(len(apply_check(answer, TEXT)["signs"]), 1)

    def test_model_failure_or_oversized_input_is_unavailable(self):
        def broken(prompt):
            raise RuntimeError("429")

        self.assertEqual(check_text(TEXT, broken)["state"], "unavailable")
        never = lambda prompt: self.fail("model must not be called")
        self.assertEqual(check_text("  ", never)["state"], "unavailable")
        self.assertEqual(check_text("a " * 1500, never)["state"], "unavailable")

    def test_the_model_gets_the_text_inside_the_instruction(self):
        seen = []
        check_text(TEXT, lambda prompt: seen.append(prompt) or reply())
        self.assertEqual(seen, [build_prompt(TEXT)])
        self.assertTrue(seen[0].endswith(TEXT))


class WholeWordsTest(unittest.TestCase):
    def test_a_quote_cut_out_of_a_word_is_dropped(self):
        for text, quote in [
            ("This involves non-mandatory overtime.", "mandatory overtime"),
            ("Your passport is never retained.", "s never"),
            ("Salary: 1,500 SAR - - Friday off.", "- -"),
            ("We keep your passports safe.", "keep your passport"),
            ("Keep the Employee's original passport.", "s original passport"),
            ("Salary: 1,500 SAR.", "500 SAR"),
            ("Shift is 12.5 hours daily.", "5 hours daily"),
        ]:
            self.assertIsNone(find_quote(quote, text), quote)

    def test_punctuation_that_does_not_join_leaves_the_quote_whole(self):
        for text, quote in [("Pay is late, 500 SAR held.", "500 SAR held"), ("'No leave' is the rule.", "No leave")]:
            self.assertEqual(find_quote(quote, text), quote)

    def test_arabic_and_written_onto_the_next_word_may_be_left_out(self):
        self.assertEqual(find_quote("لا يحق لك", "العمل عندنا، ولا يحق لك الرفض."), "لا يحق لك")


class ReplyReadingTest(unittest.TestCase):
    TEXT = "We keep your passport with us."
    SIGN = '{"signs": [{"label": "retention_of_identity_documents", "quote": "keep your passport"}]}'

    def test_one_clear_object_is_read_with_or_without_prose_or_a_fence(self):
        for answer in (self.SIGN, f"```json\n{self.SIGN}\n```", f"Here it is: {self.SIGN} Done.", f"Checking {{clause}}: {self.SIGN}"):
            self.assertEqual(len(apply_check(answer, self.TEXT)["signs"]), 1, answer)

    def test_unclear_replies_are_unavailable_and_never_no_sign(self):
        for answer in (
            f'Return {{"signs": []}} if none. Answer: {self.SIGN}',
            '{"error": {"signs": []}, "detail": "busy"}',
            '{"signs": [], "more": ',
        ):
            self.assertEqual(apply_check(answer, self.TEXT)["state"], "unavailable", answer)


if __name__ == "__main__":
    unittest.main()
