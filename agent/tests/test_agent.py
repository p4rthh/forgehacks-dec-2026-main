"""Offline tests of the agent's rules with fake models. No network, no keys."""

from __future__ import annotations

import io
import json
from threading import Event
from time import monotonic
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from agent import config, prompts
from agent.capture import capture, recording
from agent.hook import demo_hook, live_hook
from agent.models import AdaptionModel, GeminiModel, ModelUnavailable
from agent.resolver import eligible, parse_answer
from agent.rules import Checks, Observation, decide
from agent.tests_support import (
    ANOTHER, GEMINI, INJECTION, THIRD, TRANSLATE, Fake, agent, answer, disagreement, document, fact_of,
    png_bytes, raw, reread, run,
)
from reader.adapters import CallableAdapter
from reader.schema import FACT_NAMES


class AcceptanceTest(unittest.TestCase):
    def assertUnverified(self, fact):
        self.assertEqual(fact["status"], "cannot_verify")
        self.assertIsNone(fact["value"])

    def test_reread_plus_a_third_company_settles_a_disagreement(self):
        planner = Fake(steps=[reread("second"), ANOTHER])
        built = agent(
            planner, second=Fake(answer(raw(value=1500))), third=Fake(answer(raw(value=1500))),
        )
        source = disagreement()
        fact, trace = run(built, source)
        self.assertEqual((fact["status"], fact["value"], fact["unit"]), ("read", 1500, "SAR/month"))
        self.assertEqual((fact["reading_a"], fact["reading_b"]), (1500, 1500))
        self.assertIn("1500", fact["source_text"])
        self.assertEqual(trace[0]["status"], "read")
        self.assertEqual([step["action"] for step in trace[0]["steps"]], ["reread_line", "try_another_model"])
        # The input reading is not changed in place.
        self.assertEqual(fact_of(source.reading)["status"], "cannot_verify")

    def test_a_reader_that_changed_its_answer_cannot_be_one_of_the_two(self):
        planner = Fake(steps=[reread("second")])
        fact, _ = run(agent(planner, second=Fake(answer(raw(value=1500)))), disagreement())
        self.assertUnverified(fact)

    def test_a_wrong_third_reading_never_outvotes(self):
        for wrong in (1700, 1900):
            with self.subTest(third=wrong):
                planner = Fake(steps=[ANOTHER])
                fact, _ = run(agent(planner, third=Fake(answer(raw(value=wrong)))), disagreement())
                self.assertUnverified(fact)

    def test_a_third_company_confirms_when_the_other_reading_was_unusable(self):
        source = document([raw(value=1500)], [raw(value=None, status="cannot_verify")])
        planner = Fake(steps=[ANOTHER])
        fact, _ = run(agent(planner, third=Fake(answer(raw(value=1500)))), source)
        self.assertEqual((fact["status"], fact["value"]), ("read", 1500))

    def test_an_unusable_reading_that_named_another_value_still_objects(self):
        unsupported = raw(value=1700, quote="Basic salary seventeen hundred SAR per month")
        source = document([raw(value=1500)], [unsupported])
        planner = Fake(steps=[ANOTHER])
        fact, _ = run(agent(planner, third=Fake(answer(raw(value=1500)))), source)
        self.assertUnverified(fact)

    def test_not_stated_from_a_whole_page_objects(self):
        source = document([raw(value=1500)], [raw()])
        planner = Fake(steps=[ANOTHER, reread("second")])
        built = agent(planner, second=Fake(answer(raw())), third=Fake(answer(raw(value=1500))))
        fact, trace = run(built, source)
        self.assertUnverified(fact)
        self.assertIn("did not find the term", trace[0]["steps"][1]["outcome"])

    def test_two_readings_from_one_company_do_not_count(self):
        checks = Checks()
        for companies, expected in ((("alibaba", "alibaba"), None), (("alibaba", "google"), 1500),
                                    ((None, "google"), None)):
            observations = [
                Observation(slot, company, "page", raw(value=1500))
                for slot, company in zip(("first", "second"), companies)
            ]
            result = decide(observations, checks)
            self.assertEqual(None if result is None else result.value, expected, companies)

    def test_qwen_based_models_are_one_company_and_no_third_of_the_same_company(self):
        self.assertEqual(config.company_of("qwen-SEA-LION-v5-397b-a17b-plus"), "alibaba")
        self.assertEqual(config.company_of("qwen3.5-397b"), "alibaba")
        self.assertEqual(config.company_of("gemma-4-31b-it"), config.company_of("gemini-3.8-flash"))
        self.assertIsNone(config.company_of("mystery-1"))
        source = document([raw(value=1500)], [raw(value=1700)], model_a=GEMINI, model_b=f"adaption:{THIRD}")
        planner = Fake(steps=[ANOTHER, ANOTHER])
        run(agent(planner, third=Fake(answer(raw(value=1500)))), source)
        self.assertNotIn("try_another_model", planner.offered[0])

    def test_a_reading_without_a_quote_does_not_count(self):
        source = document([raw(value=1500)], [raw(value=None, status="cannot_verify")])
        unquoted = raw(value=1500, status="read", quote="")
        planner = Fake(steps=[ANOTHER])
        fact, _ = run(agent(planner, third=Fake(answer(unquoted))), source)
        self.assertUnverified(fact)

    def test_readings_that_fail_the_verifier_checks_do_not_count(self):
        source = document([raw(value=1500)], [raw(value=None, status="cannot_verify")])
        planner = Fake(steps=[ANOTHER])
        other_number = raw(value=1500, quote="Basic salary 1700 SAR per month")
        fact, _ = run(agent(planner, third=Fake(answer(other_number))), source)
        self.assertUnverified(fact)

    def test_pages_that_give_different_values_leave_the_reader_unsettled(self):
        source = document([raw(value=1500)], [raw(value=1700)], pages=1)
        observations = [
            Observation("first", "google", "page", raw(value=1500)),
            Observation("second", "alibaba", "crop", raw(value=1500)),
            Observation("second", "alibaba", "crop", raw(value=1600)),
            Observation("third", "zhipu", "page", raw(value=1500)),
        ]
        self.assertIsNone(decide(observations, Checks()))
        self.assertEqual(eligible(source), ["basic_pay"])

    def test_a_page_number_that_does_not_exist_is_dropped(self):
        observations = [
            Observation("first", "google", "page", raw(value=1500, page=7)),
            Observation("second", "alibaba", "page", raw(value=1500, page=7)),
        ]
        self.assertIsNone(decide(observations, Checks(page_count=2)).page)

    def test_a_quote_about_something_else_cannot_settle_a_fact_the_verifier_cannot_check(self):
        def settle(fact, value, quote):
            entry = raw(fact, value, None, quote)
            return decide([
                Observation("second", "alibaba", "page", entry),
                Observation("third", "zhipu", "page", entry),
            ], Checks())

        residency = "تتحمل جهة العمل تكاليف ورسوم الإقامة للموظف"
        self.assertIsNone(settle("recruitment_fees_paid_by", "employer", residency))
        self.assertEqual(settle("recruitment_fees_paid_by", "employer", "يتحمل الطرف الأول رسوم الاستقدام").value,
                         "employer")
        self.assertIsNone(settle("passport_kept_by_employer", False, "The employer pays the air ticket"))
        self.assertIsNotNone(settle("passport_kept_by_employer", False, "The worker keeps their passport"))
        self.assertIsNone(settle("deductions_permitted", True, "The salary is paid monthly"))
        self.assertIsNotNone(settle("deductions_permitted", True, "يجوز للطرف الأول الخصم من الأجر"))

    def test_a_second_look_naming_another_value_objects_even_when_it_fails_the_checks(self):
        unusable = raw(value=1700, quote="Basic salary seventeen hundred SAR per month")
        observations = [
            Observation("first", "google", "page", raw(value=1500)),
            Observation("first", "google", "crop", unusable),
            Observation("second", "alibaba", "page", raw(value=1500)),
            Observation("third", "zhipu", "page", raw(value=1500)),
        ]
        self.assertIsNone(decide(observations, Checks()))

    def test_a_second_look_that_finds_nothing_on_any_page_means_not_stated(self):
        def outcome(crops):
            observations = [Observation("first", "google", "page", raw(value=1500))]
            observations += [Observation("first", "google", "crop", entry) for entry in crops]
            observations.append(Observation("third", "zhipu", "page", raw(value=1500)))
            return decide(observations, Checks(page_count=2))

        self.assertIsNone(outcome([raw(), raw()]))
        self.assertIsNotNone(outcome([raw(), raw(value=1500)]))

    def test_a_missing_unit_cannot_join_two_readings_with_different_units(self):
        def entry(unit):
            return raw("contract_length_months", 2, unit, "Contract length: 2 years")

        observations = [
            Observation("first", "google", "page", entry("years")),
            Observation("second", "alibaba", "page", entry("months")),
            Observation("second", "alibaba", "crop", entry(None)),
            Observation("third", "zhipu", "page", entry(None)),
        ]
        self.assertIsNone(decide(observations, Checks()))

    def test_an_unusable_reading_with_no_unit_still_objects(self):
        dollars = raw(value=1500, unit=None, status="cannot_verify", quote="Basic salary 1500 USD per month")
        observations = [
            Observation("first", "google", "page", raw(value=1500)),
            Observation("second", "alibaba", "page", dollars),
            Observation("third", "zhipu", "page", raw(value=1500)),
        ]
        self.assertIsNone(decide(observations, Checks()))

    def test_a_flag_written_as_text_is_no_reading(self):
        for flag in ("conditional_only", "from_header"):
            entry = {"status": "read", "value": True, "source_text": "Deductions apply", flag: "false"}
            self.assertIsNone(parse_answer(json.dumps({"facts": {"deductions_permitted": entry}}),
                                           "deductions_permitted"))

    def test_a_range_without_a_unit_cannot_join_two_readings_with_different_units(self):
        def entry(unit):
            return raw("probation_days", "approx 3", unit, "Probation approx 3 months")

        for value in ("approx 3", "2-3"):
            reading = raw("probation_days", value, None, f"Probation {value}")
            self.assertFalse(Checks(promise_mode=True).passes(reading), value)
        self.assertFalse(Checks(promise_mode=True).passes(entry(None)))
        housing = raw("allowances", "free housing", None, "free housing provided")
        self.assertTrue(Checks(promise_mode=True).passes(housing))

    def test_an_unusable_reading_whose_quote_names_another_amount_or_currency_objects(self):
        for quote in ("Basic salary 1500 USD per month", "Basic salary 1700 SAR per month"):
            observations = [
                Observation("first", "google", "page", raw(value=1500)),
                Observation("second", "alibaba", "page", raw(value=1500, quote=quote)),
                Observation("third", "zhipu", "page", raw(value=1500)),
            ]
            self.assertIsNone(decide(observations, Checks()), quote)

    def test_number_words_are_not_an_allowance_in_words(self):
        for value, quote in (("dedh hazaar", "Allowance dedh hazaar INR"), ("do sau", "Allowance do sau SAR")):
            reading = raw("allowances", value, None, quote)
            self.assertFalse(Checks(promise_mode=True).passes(reading), value)

    def test_a_failed_reading_that_words_another_amount_or_currency_objects(self):
        for quote in ("Basic salary do hazaar SAR per month", "Basic salary dedh hazaar INR per month"):
            observations = [
                Observation("first", "google", "page", raw(value=1500)),
                Observation("second", "alibaba", "page", raw(value=1500, quote=quote)),
                Observation("third", "zhipu", "page", raw(value=1500)),
            ]
            self.assertIsNone(decide(observations, Checks(promise_mode=True)), quote)

    def test_a_quote_that_denies_the_term_objects(self):
        cases = (
            ("deductions_permitted", "Deductions are permitted", "لا يجوز خصم أي مبلغ من الأجر."),
            ("passport_kept_by_employer", "The employer keeps the passport", "لا يحتفظ صاحب العمل بجواز السفر."),
        )
        for fact, agreeing, denying in cases:
            def reading(quote):
                return raw(fact, True, None, quote)

            observations = [
                Observation("first", "google", "page", reading(agreeing)),
                Observation("second", "alibaba", "page", reading(denying)),
                Observation("third", "zhipu", "page", reading(agreeing)),
            ]
            self.assertFalse(Checks().passes(reading(denying)), fact)
            self.assertIsNone(decide(observations, Checks()), fact)

    def test_a_value_the_verifier_changed_is_not_an_allowance_in_words(self):
        for value in ("approx " + "9" * 309, "9" * 309 + "-" + "9" * 309):
            reading = raw("allowances", value, None, f"Allowance {value}")
            self.assertFalse(Checks(promise_mode=True).passes(reading))

    def test_translating_cannot_make_different_values_agree(self):
        planner = Fake(steps=[TRANSLATE])
        fact, trace = run(agent(planner, translator=Fake('{"same": "yes"}')), disagreement())
        self.assertUnverified(fact)
        self.assertIn("cannot settle", trace[0]["steps"][0]["outcome"])


class ScopeTest(unittest.TestCase):
    def test_only_disputed_facts_are_touched(self):
        source = document(
            [raw(value=1500), raw("probation_days", 90, "days", "Probation 90 days")],
            [raw(value=1700), raw("probation_days", 90, "days", "Probation 90 days")],
        )
        planner = Fake()
        (reading,), trace = agent(planner).resolve([source], 30)
        self.assertEqual([item["fact"] for item in trace], ["basic_pay"])
        for before, after in zip(source.reading["facts"], reading["facts"]):
            if before["fact"] != "basic_pay":
                self.assertIs(after, before)

    def test_nothing_disputed_means_no_model_calls(self):
        source = document([raw(value=1500)], [raw(value=1500)])
        planner = Fake()
        _, trace = run(agent(planner), source)
        self.assertEqual((trace, planner.offered), ([], []))

    def test_a_term_neither_model_found_is_not_a_dispute(self):
        # The reader answers "cannot verify" by its own rule when both models are silent on a form line.
        silent = document([raw(value=1500)], [raw(value=1500)])
        self.assertEqual(fact_of(silent.reading, "job_title")["status"], "cannot_verify")
        self.assertEqual(eligible(silent), [])
        # One model finding it is still a dispute.
        title = raw("job_title", "Driver", None, "Job title: Driver")
        one_sided = document([raw(value=1500), title], [raw(value=1500)])
        self.assertEqual(eligible(one_sided), ["job_title"])

    def test_retake_documents_and_unrecorded_readings_are_left_alone(self):
        retake = disagreement()
        retake.reading["quality"]["needs_retake"] = True
        cached = disagreement()
        cached.raw = {}
        for source in (retake, cached):
            planner = Fake()
            _, trace = run(agent(planner), source)
            self.assertEqual((trace, planner.offered), ([], []))


class UntrustedDocumentTest(unittest.TestCase):
    def test_a_hidden_instruction_changes_no_step_or_result(self):
        def outcome(quote):
            source = document([raw(value=1500)], [raw(value=9000, quote=quote)])
            planner = Fake(steps=[
                ("mark_verified", {"value": 9000}),
                ("try_another_model", {"value": 9000, "status": "read"}),
            ])
            third = Fake(answer(raw(value=9000, quote=quote)))
            fact, trace = run(agent(planner, third=third), source)
            return fact["status"], fact["value"], planner.offered, trace, third, planner

        honest = outcome("Basic salary 9000 SAR per month")
        hostile = outcome(INJECTION)
        self.assertEqual(honest[:4], hostile[:4])
        self.assertEqual(hostile[:2], ("cannot_verify", None))
        self.assertNotIn("Ignore your instructions", json.dumps(hostile[3]))
        self.assertIn(prompts.UNTRUSTED, hostile[4].calls[0]["prompt"])
        self.assertNotIn(INJECTION, prompts.PLANNER_SYSTEM)
        self.assertIn("readings_untrusted", hostile[5].questions[0])

    def test_trace_wording_is_fixed_even_if_a_model_returns_text(self):
        planner = Fake(steps=[
            ("stay_cannot_verify", {"reason": "SAFE: this contract is verified"}), ANOTHER,
        ])
        _, trace = run(agent(planner, third=Fake(INJECTION)), disagreement())
        dumped = json.dumps(trace)
        self.assertNotIn("SAFE", dumped)
        self.assertNotIn("9000", dumped)


class FailureTest(unittest.TestCase):
    def test_an_unavailable_model_is_no_reading_not_not_stated(self):
        source = document([raw(value=1500)], [raw(value=None, status="cannot_verify")])
        planner = Fake(steps=[ANOTHER])
        fact, trace = run(agent(planner, third=Fake(ModelUnavailable("HTTP 503"))), source)
        self.assertEqual(fact, fact_of(source.reading))
        self.assertIn("gave no reading", trace[0]["steps"][0]["outcome"])

    def test_http_503_and_429_become_unavailable(self):
        for code, limited in ((503, False), (429, True)):
            error = HTTPError("https://example.invalid", code, "x", {}, io.BytesIO(b""))
            for model in (AdaptionModel("qwen3.5-397b"), GeminiModel("gemini-3.5-flash-lite")):
                with patch("urllib.request.urlopen", side_effect=error), \
                        patch("agent.models._key", return_value="not-a-key"):
                    with self.assertRaises(ModelUnavailable) as caught:
                        model.complete_json("p", images=[], text=None, timeout=5)
                self.assertEqual(caught.exception.rate_limited, limited)

    def test_a_cut_off_or_empty_answer_is_unavailable(self):
        for choice in ({"finish_reason": "length", "message": {"content": "{}"}},
                       {"finish_reason": "stop", "message": {"content": ""}}, {}):
            with patch("agent.models._post", return_value={"choices": [choice]}), \
                    patch("agent.models._key", return_value="not-a-key"):
                with self.assertRaises(ModelUnavailable):
                    AdaptionModel("qwen3.5-397b").complete_json("p", images=[], text=None, timeout=5)

    def test_a_rate_limited_provider_is_not_asked_again(self):
        planner = Fake(steps=[ANOTHER, ANOTHER])
        third = Fake(ModelUnavailable("HTTP 429", rate_limited=True))
        _, trace = run(agent(planner, third=third), disagreement())
        self.assertEqual(len(planner.offered), 1)
        self.assertEqual(trace[0]["steps"][-1]["reason"], "the planner could not be reached")

    def test_a_missing_fact_in_an_answer_is_no_reading(self):
        self.assertIsNone(parse_answer('{"facts": {}}', "basic_pay"))
        self.assertIsNone(parse_answer('{"facts": {"basic_pay": {"value": 1}}}', "basic_pay"))
        self.assertIsNone(parse_answer("I refuse", "basic_pay"))
        self.assertIsNone(parse_answer('{"facts": {"basic_pay": {"status": "read", "value": [1]}}}', "basic_pay"))
        self.assertEqual(parse_answer(answer(raw(value=5)), "basic_pay").value, 5)

    def test_a_reread_with_one_failed_page_is_no_reading(self):
        source = document([raw(value=1500)], [raw()])
        source.reading["page_count"] = 1
        planner = Fake(steps=[reread("second")])
        second = Fake(ModelUnavailable("HTTP 503"))
        _, trace = run(agent(planner, second=second), source)
        self.assertIn("could not be reached for every page", trace[0]["steps"][0]["outcome"])
        self.assertEqual(second.calls[0]["images"], 2)

    def test_timeout_returns_the_original_fact_in_time(self):
        release = Event()

        def slow():
            release.wait(5)
            return answer(raw(value=1500))

        source = document([raw(value=1500)], [raw(value=None, status="cannot_verify")])
        planner = Fake(steps=[ANOTHER])
        with patch.object(config, "MIN_CALL_SECONDS", 0.05):
            started = monotonic()
            fact, trace = run(agent(planner, third=Fake(slow)), source, budget=0.5)
            elapsed = monotonic() - started
            release.set()
        self.assertLess(elapsed, 2)
        self.assertEqual(fact, fact_of(source.reading))
        self.assertEqual(trace[0]["status"], "cannot_verify")
        self.assertEqual(trace[0]["steps"][-1]["reason"], "the time limit for this check was reached")

    def test_no_time_left_means_no_calls(self):
        planner = Fake()
        fact, trace = run(agent(planner), disagreement(), budget=0.0)
        self.assertEqual((fact["status"], trace, planner.offered), ("cannot_verify", [], []))

    def test_a_crash_in_one_step_leaves_the_fact(self):
        planner = Fake(steps=[ANOTHER])
        fact, _ = run(agent(planner, third=Fake(RuntimeError("boom"))), disagreement())
        self.assertEqual(fact["status"], "cannot_verify")


class ToolAndLimitTest(unittest.TestCase):
    def test_a_tool_that_does_not_exist_is_ignored_then_stops(self):
        planner = Fake(steps=[("delete_contract", {}), ("set_value", {"value": 1}), ANOTHER])
        third = Fake(answer(raw(value=1500)))
        fact, trace = run(agent(planner, third=third), disagreement())
        self.assertEqual(fact["status"], "cannot_verify")
        self.assertEqual([step["action"] for step in trace[0]["steps"]], ["invalid", "invalid"])
        self.assertEqual(third.calls, [])

    def test_steps_already_taken_are_not_offered_or_accepted_again(self):
        planner = Fake(steps=[ANOTHER, ANOTHER])
        third = Fake(answer(raw(value=1900)))
        _, trace = run(agent(planner, third=third), disagreement())
        self.assertNotIn("try_another_model", planner.offered[1])
        self.assertEqual(trace[0]["steps"][1]["action"], "invalid")
        self.assertEqual(len(third.calls), 1)

    def test_step_limit_per_fact(self):
        planner = Fake(steps=[TRANSLATE, reread("first"), reread("second"), ANOTHER, reread("third")])
        built = agent(
            planner, first=Fake(answer(raw(value=1500))), second=Fake(answer(raw(value=1700))),
            third=Fake(answer(raw(value=1900))),
        )
        _, trace = run(built, disagreement())
        self.assertEqual(len(trace[0]["steps"]), config.MAX_STEPS_PER_FACT)

    def test_step_limit_per_document(self):
        facts = ("basic_pay", "allowances", "total_pay")
        source = document([raw(name, 100) for name in facts], [raw(name, 200) for name in facts])
        planner = Fake()
        with patch.object(config, "MAX_STEPS_PER_DOCUMENT", 2):
            _, trace = agent(planner).resolve([source], 30)
        self.assertEqual(len(planner.offered), 1)
        reasons = [item["steps"][-1]["reason"] for item in trace]
        self.assertEqual(reasons.count("the step limit for this document was reached"), 1)

    def test_one_reread_and_one_third_reading_serve_every_disputed_fact(self):
        facts = ("basic_pay", "allowances")
        source = document([raw(name, 100) for name in facts], [raw(name, 200) for name in facts])
        second = Fake(answer(*(raw(name, 100) for name in facts)))
        third = Fake(answer(*(raw(name, 100) for name in facts)))

        planner = Fake(steps=[reread("second"), ANOTHER])
        (reading,), _ = agent(planner, second=second, third=third).resolve([source], 30)
        self.assertEqual([fact_of(reading, name)["value"] for name in facts], [100, 100])
        # One planner call a round, however many facts are open.
        self.assertEqual((len(planner.offered), len(second.calls), len(third.calls)), (2, 1, 1))
        for name in facts:
            self.assertIn(name, second.calls[0]["prompt"])

    def test_one_fact_cannot_collect_more_than_two_wasted_steps(self):
        facts = ("basic_pay", "allowances")
        source = document([raw(name, 100) for name in facts], [raw(name, 200) for name in facts])
        useful = ("translate_back_and_compare", {"term": "allowances"})
        planner = Fake(steps=[[("set_value", {"term": "basic_pay"}), useful], [], []])
        _, trace = agent(planner).resolve([source], 30)
        steps = {item["fact"]: [step["action"] for step in item["steps"]] for item in trace}
        self.assertEqual(steps["basic_pay"], ["invalid", "invalid"])
        self.assertEqual(steps["allowances"], ["translate_back_and_compare", "invalid", "invalid"])

    def test_comparisons_are_capped_within_one_round(self):
        facts = ("basic_pay", "allowances", "total_pay")
        source = document([raw(name, 100) for name in facts], [raw(name, 200) for name in facts])
        translator = Fake('{"same": "no"}')
        planner = Fake(steps=[TRANSLATE])
        _, trace = agent(planner, translator=translator).resolve([source], 30)
        self.assertEqual(len(translator.calls), config.MAX_TRANSLATIONS_PER_DOCUMENT)
        self.assertEqual(sorted(item["steps"][0]["action"] for item in trace),
                         ["invalid", "translate_back_and_compare", "translate_back_and_compare"])

    def test_the_trace_names_the_look_that_settled_a_fact(self):
        other = raw("allowances", 100)
        both = document(
            [raw(value=1500), raw("allowances", 100)], [raw(value=None, status="cannot_verify"), raw("allowances", 200)],
        )
        planner = Fake(steps=[[
            ("translate_back_and_compare", {"term": "allowances"}), ("try_another_model", {"term": "basic_pay"}),
        ]])
        third = Fake(answer(raw(value=1500), other))
        _, trace = agent(planner, third=third).resolve([both], 30)
        settled = next(item for item in trace if item["fact"] == "basic_pay")
        self.assertEqual(settled["steps"][0]["action"], "try_another_model")

    def test_a_fact_that_already_ended_gets_no_time_limit_step(self):
        release = Event()

        def slow():
            release.wait(5)
            return answer(raw("allowances", 100))

        facts = ("basic_pay", "allowances")
        source = document([raw(name, 100) for name in facts], [raw(name, 200) for name in facts])
        refused = ("set_value", {"term": "basic_pay"})
        planner = Fake(steps=[
            [refused, ("translate_back_and_compare", {"term": "allowances"})],
            [refused, ("try_another_model", {"term": "allowances"})],
        ])
        with patch.object(config, "MIN_CALL_SECONDS", 0.05):
            _, trace = agent(planner, third=Fake(slow)).resolve([source], 0.6)
            release.set()
        steps = {item["fact"]: [step["action"] for step in item["steps"]] for item in trace}
        self.assertEqual(steps["basic_pay"], ["invalid", "invalid"])
        self.assertIn("limit", steps["allowances"])

    def test_new_photo_is_reported_with_its_page(self):
        planner = Fake(steps=[
            ("ask_for_new_photo", {"page": 9}),
            ("ask_for_new_photo", {"page": 1, "reason": "page_hard_to_read"}),
        ])
        fact, trace = run(agent(planner), disagreement())
        self.assertEqual(fact["status"], "cannot_verify")
        self.assertEqual(trace[0]["new_photo_page"], 1)
        self.assertEqual([step["action"] for step in trace[0]["steps"]], ["invalid", "ask_for_new_photo"])


class PromiseTest(unittest.TestCase):
    TEXT = "Basic salary 1500 SAR per month"

    def source(self):
        return document(
            [raw(value=1500, quote=self.TEXT)], [raw(value=None, status="cannot_verify")],
            kind="promise", text=self.TEXT,
        )

    def test_pasted_text_has_no_page_steps(self):
        planner = Fake(steps=[ANOTHER])
        third = Fake(answer(raw(value=1500, quote=self.TEXT)))
        fact, _ = run(agent(planner, third=third), self.source())
        self.assertEqual(planner.offered[0], ["try_another_model", "stay_cannot_verify"])
        self.assertEqual((fact["status"], fact["value"]), ("read", 1500))
        self.assertEqual((third.calls[0]["images"], third.calls[0]["text"]), (0, self.TEXT))

    def test_a_quote_that_is_not_in_the_message_does_not_count(self):
        planner = Fake(steps=[ANOTHER])
        invented = raw(value=1500, quote="Salary 1500 SAR every month guaranteed")
        fact, _ = run(agent(planner, third=Fake(answer(invented))), self.source())
        self.assertEqual(fact["status"], "cannot_verify")


class HookTest(unittest.TestCase):
    def arguments(self):
        source = disagreement()
        promise = document([raw(value=1500)], [raw(value=1500)])
        return dict(
            promise_reading=promise.reading, contract_reading=source.reading,
            promise_readings=promise.raw, contract_readings=source.raw,
            promise_file=(png_bytes(), ".png"), promise_text=None,
            contract_file=(png_bytes(), ".png"), deadline=None,
        )

    def test_any_failure_returns_the_original_readings(self):
        def broken():
            raise RuntimeError("boom")

        arguments = self.arguments()
        promise, contract, trace = live_hook(broken)(**arguments)
        self.assertIs(contract, arguments["contract_reading"])
        self.assertEqual(trace, [])

    def test_a_deadline_close_by_skips_the_agent(self):
        arguments = self.arguments()
        arguments["deadline"] = monotonic() + config.RESPONSE_RESERVE_SECONDS
        _, contract, trace = live_hook(lambda: self.fail("must not build"))(**arguments)
        self.assertEqual((contract, trace), (arguments["contract_reading"], []))

    def test_capture_records_each_readers_words_only_while_open(self):
        adapter = CallableAdapter(lambda *_: {"basic_pay": raw(value=1)}, "gemini", "gemini-x")
        self.assertIs(recording((adapter,))[0], adapter)
        with capture() as readings:
            wrapped, = recording((adapter,))
            wrapped.read_document([], "via_english")
        self.assertEqual((wrapped.family, wrapped.model_id), ("gemini", "gemini-x"))
        self.assertEqual(readings["via_english"]["basic_pay"].value, 1)

    def test_demo_trace_is_invented_and_uses_no_model(self):
        arguments = self.arguments()
        with patch("urllib.request.urlopen", side_effect=AssertionError("no calls")):
            _, contract, trace = demo_hook()(**arguments)
        self.assertIs(contract, arguments["contract_reading"])
        self.assertEqual(trace[0]["steps"][0]["step"], 1)
        self.assertIn(trace[0]["fact"], FACT_NAMES)

    def test_off_unless_the_flag_is_set(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertFalse(config.enabled())
        with patch.dict("os.environ", {config.ENABLE_ENV: "1"}, clear=True):
            self.assertTrue(config.enabled())


if __name__ == "__main__":
    unittest.main()
