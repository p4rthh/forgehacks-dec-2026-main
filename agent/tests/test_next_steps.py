"""The next step code gives for a fact that ends "Cannot verify". Offline."""

from __future__ import annotations

import json
import re
import unittest

from agent import next_steps
from agent.hook import DEMO_TRACE
from agent.tests_support import Fake, answer, check, document, fact_of, raw, reread, step_for
from reader.schema import FACT_NAMES

VERDICTS = re.compile(
    r"\b(legal|illegal|safe|unsafe|scam|fraud|cheat|fake|verified)\b|कानूनी|गैरकानूनी|धोखा|घोटाला|सुरक्षित|फर्जी",
    re.IGNORECASE,
)
PASSPORT = "The employer keeps the passport"


def unsure(quote="Basic salary ____ SAR per month", page=1, fact="basic_pay"):
    entry = raw(fact, None, None, quote, status="cannot_verify")
    entry.page = page
    return entry


class NormalCaseTest(unittest.TestCase):
    def one(self, first, second, planner=None, **options):
        _, contract, _, steps, _ = check(first, second, planner, **options)
        return contract, step_for(steps, first[0].fact)

    def test_two_different_figures_on_one_page(self):
        _, step = self.one([raw(value=1500)], [raw(value=1700)])
        self.assertEqual((step["action"], step["page"]), ("check_page", 1))
        self.assertIn("page 1 of the contract", step["en"])
        self.assertIn("अनुबंध के पेज 1", step["hi"])
        # The value is never stated or implied.
        self.assertNotRegex(step["en"] + step["hi"], "1500|1700")

    def test_a_page_both_readers_give_is_named_and_one_they_differ_on_is_not(self):
        _, same = self.one([raw(value=1500, page=2)], [raw(value=1700, page=2)], pages=3)
        self.assertEqual((same["action"], same["page"]), ("check_page", 2))
        _, differ = self.one([raw(value=1500, page=2)], [raw(value=1700, page=3)], pages=3)
        self.assertEqual((differ["action"], differ["page"]), ("ask_question", None))

    def test_one_readers_word_alone_does_not_name_a_page(self):
        _, step = self.one([raw(value=1500, page=2)], [raw()], pages=3)
        self.assertEqual((step["action"], step["page"]), ("ask_question", None))

    def test_two_models_of_one_company_or_of_no_known_one_do_not_evidence_a_page(self):
        for models in (("gemini:gemini-3.5-flash-lite", "gemini:gemini-3.8-flash"),
                       ("gemini:gemini-3.5-flash-lite", "x:mystery"), ("", "")):
            with self.subTest(models):
                source = document([raw(value=1500, page=2)], [raw(value=1700, page=2)], pages=3,
                                  model_a=models[0], model_b=models[1])
                source.contents, source.extension = b"x", ".png"
                step = step_for(next_steps.build([source], [source.reading]))
                self.assertIsNone(step["page"])

    def test_the_planner_is_told_the_default_even_when_it_is_a_new_photo(self):
        _, _, _, _, planner = check([unsure()], [unsure()])
        term = next(case for case in json.loads(planner.questions[0])["open_terms"] if case["term"] == "basic_pay")
        self.assertEqual((term["default_next_step"], term["next_steps"]), ("retake_page", ["ask_question"]))

    def test_a_finished_fact_takes_no_later_reading_so_its_trace_and_step_agree(self):
        planner = Fake(steps=[[
            ("ask_for_new_photo", {"term": "basic_pay"}),
            ("reread_line", {"term": "allowances", "reader": "second"}),
        ]])
        second = Fake(answer(raw(value=1500), raw("allowances", 100)))
        _, _, trace, steps, _ = check(
            [unsure(), raw("allowances", 100)], [unsure(), raw("allowances", 200)], planner, second=second,
        )
        self.assertEqual(len(second.calls), 1)
        done = next(item for item in trace if item["fact"] == "basic_pay" and item["document"] == "contract")
        self.assertEqual((done["new_photo_page"], step_for(steps)["action"]), (1, "retake_page"))

    def test_terms_about_conduct_get_a_question_first(self):
        first = [raw("passport_kept_by_employer", True, None, PASSPORT)]
        second = [raw("passport_kept_by_employer", False, None, "The worker keeps the passport")]
        _, step = self.one(first, second)
        self.assertEqual((step["action"], step["page"]), ("ask_question", None))
        self.assertIn("passport", step["en"])
        _, chosen = self.one(first, second, Fake(steps=[("stay_cannot_verify", {"next_step": "check_page"})]))
        self.assertEqual((chosen["action"], chosen["page"]), ("check_page", 1))

    def test_a_line_a_reader_could_not_read_asks_for_a_new_photo_of_that_page(self):
        _, step = self.one([unsure(page=2)], [unsure(page=2)], pages=2)
        self.assertEqual((step["action"], step["page"]), ("retake_page", 2))
        self.assertIn("page 2", step["en"])
        # Every page passed the photo check, so nothing here says the photo is blurred.
        self.assertNotRegex(step["en"], "(?i)blur|dark|glare|line")

    def test_an_unsupported_reading_offers_a_new_photo_only_as_a_choice(self):
        source = [raw(value=1500, quote="Basic salary 1700 SAR per month")], [raw()]
        _, step = self.one(*source)
        self.assertEqual((step["action"], step["page"]), ("ask_question", None))
        planner = Fake(steps=[("ask_for_new_photo", {})])
        _, contract, trace, steps, planner = check(*source, planner)
        self.assertEqual((step_for(steps)["action"], step_for(steps)["page"]), ("retake_page", 1))
        self.assertEqual(trace[0]["new_photo_page"], 1)

    def test_a_term_no_reader_found_gets_a_question_and_no_page(self):
        _, contract, trace, steps, _ = check([raw(value=1500)], [raw(value=1500)])
        step = step_for(steps, "job_title")
        self.assertEqual((step["action"], step["page"]), ("ask_question", None))

    def test_every_unverified_fact_of_both_documents_has_exactly_one_step(self):
        promise, contract, _, steps, _ = check([raw(value=1500)], [raw(value=1700)])
        for kind, reading in (("promise", promise), ("contract", contract)):
            open_facts = [item["fact"] for item in reading["facts"] if item["status"] == "cannot_verify"]
            self.assertEqual(sorted(open_facts), sorted(item["fact"] for item in steps if item["document"] == kind))

    def test_a_settled_fact_has_no_next_step(self):
        planner = Fake(steps=[reread("second")])
        _, contract, _, steps, _ = check(
            [raw(value=1500)], [raw(value=None, status="cannot_verify")], planner,
            second=Fake(answer(raw(value=1500))),
        )
        self.assertEqual(fact_of(contract)["status"], "read")
        self.assertNotIn(("contract", "basic_pay"), [(item["document"], item["fact"]) for item in steps])

    def test_a_typed_promise_never_names_a_page_or_asks_for_a_photo(self):
        text = "Basic salary 1500 SAR per month"
        promise = document([raw(value=1500, quote=text)], [unsure(text)], kind="promise", text=text)
        _, _, _, steps, _ = check([raw(value=1500)], [raw(value=1700)], promise=promise)
        for step in steps:
            if step["document"] == "promise":
                self.assertIn(step["action"], ("ask_question", "check_document"))
                self.assertIsNone(step["page"])
                self.assertIn("job promise", step["en"])

    def test_without_each_readers_words_only_the_general_step_is_given(self):
        source = document([raw(value=1500)], [raw(value=1700)])
        source.raw = {}
        source.contents, source.extension = b"x", ".png"
        steps = next_steps.build([source], [source.reading])
        step = step_for(steps)
        self.assertEqual((step["action"], step["page"]), ("check_document", None))

    def test_a_document_that_needs_a_new_photo_already_gets_no_step(self):
        source = document([raw(value=1500)], [raw(value=1700)])
        source.reading["quality"]["needs_retake"] = True
        self.assertEqual(next_steps.build([source], [source.reading]), [])


class ComparisonTest(unittest.TestCase):
    """What only the finished comparison can tell: it adds steps and changes none."""

    def result(self, status="cannot_verify", **recruiter):
        return {"facts": [{"fact": name, "status": status if name == "total_pay" else "same"}
                          for name in FACT_NAMES], **recruiter}

    def test_a_row_code_could_not_compare_gets_a_question(self):
        (item,) = next_steps.complete([], self.result())
        self.assertEqual((item["fact"], item["action"], item["page"]), ("total_pay", "ask_question", None))
        self.assertIn("compare", item["en"])
        self.assertIn("total pay", item["en"])
        self.assertIn("कुल वेतन", item["hi"])

    def test_a_row_that_already_has_a_step_gets_no_second_one(self):
        steps = [next_steps.step("promise", "total_pay", "ask_question", None)]
        self.assertEqual(next_steps.complete(steps, self.result()), steps)

    def test_a_row_that_was_compared_gets_none(self):
        for status in ("same", "changed", "missing"):
            self.assertEqual(next_steps.complete([], self.result(status)), [])

    def test_the_recruiters_name_and_licence_get_a_step_for_each_paper_not_read(self):
        def pair(promise, contract):
            return {"promise": {"status": promise, "value": "Invented Agency"},
                    "contract": {"status": contract, "value": None}}

        steps = next_steps.complete([], self.result("same", recruiter_facts={
            "recruiting_agent_name": pair("read", "cannot_verify"),
            "recruiting_agent_license": pair("cannot_verify", "cannot_verify"),
            "recruitment_fee_amount": pair("cannot_verify", "cannot_verify"),
        }))
        self.assertEqual([(s["document"], s["fact"]) for s in steps], [
            ("contract", "recruiting_agent_name"),
            ("contract", "recruiting_agent_license"), ("promise", "recruiting_agent_license"),
        ])
        for item in steps:
            self.assertEqual((item["action"], item["page"]), ("ask_question", None))
            self.assertNotIn("Invented Agency", item["en"] + item["hi"])

    def test_the_new_wording_is_plain_text_with_no_verdict(self):
        sentences = [*next_steps.NOT_COMPARED, *(s for pair in next_steps.RECRUITER.values() for s in pair)]
        for sentence in sentences:
            for word in ("safe", "legal", "scam", "fraud", "<", "http"):
                self.assertNotIn(word, sentence.lower())


class WordingTest(unittest.TestCase):
    def every_sentence(self):
        for fact in FACT_NAMES:
            for kind in ("promise", "contract"):
                for action in next_steps.ACTIONS:
                    yield fact, next_steps.step(kind, fact, action, 2)

    def test_every_fact_has_its_own_question_in_both_languages(self):
        self.assertEqual(set(next_steps.FACTS), set(FACT_NAMES))
        for column in range(4):
            self.assertEqual(len({words[column] for words in next_steps.FACTS.values()}), len(FACT_NAMES))

    def test_wording_is_plain_text_with_no_verdict(self):
        for _, step in self.every_sentence():
            for language in ("en", "hi"):
                text = step[language]
                self.assertNotRegex(text, r"[<>{}]|https?:|www\.|^[=+\-@]")
                self.assertNotRegex(text, VERDICTS)
            self.assertRegex(step["hi"], "[ऀ-ॿ]")
            self.assertNotRegex(step["en"], "[ऀ-ॿ]")

    def test_only_a_page_step_names_a_page(self):
        for _, step in self.every_sentence():
            named = step["action"] in ("retake_page", "check_page")
            self.assertEqual(step["page"], 2 if named else None)
            self.assertEqual("page 2" in step["en"], named)
            self.assertEqual("पेज 2" in step["hi"], named)

    def test_the_demo_step_is_invented_and_uses_the_same_wording(self):
        record = json.loads(DEMO_TRACE.read_text(encoding="utf-8"))
        self.assertIs(record["invented"], True)
        self.assertTrue(record["next_steps"])
        for item in record["next_steps"]:
            self.assertEqual(item, next_steps.step(item["document"], item["fact"], item["action"], item["page"]))


if __name__ == "__main__":
    unittest.main()
