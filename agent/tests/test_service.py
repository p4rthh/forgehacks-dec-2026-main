"""The agent inside the check service: a real HTTP request, fake models."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from agent.capture import recording
from agent.hook import live_hook
from agent.tests_support import Fake, agent, answer, invented_agent, raw
from api.reading_service import CheckReaders, configured_readers
from api.test_check_server import image, request, running
from reader.adapters import CallableAdapter
from reader.pipeline import DocumentReaderPipeline

PARTS = [("promise_text", b"Basic salary 1500 SAR per month"), ("contract_file", image())]


def readers(hook):
    def adapter(value, family, model_id):
        return CallableAdapter(lambda *_: {"basic_pay": raw(value=value)}, family, model_id)

    def contract(path):
        first = adapter(1500, "gemini", "gemini-3.5-flash-lite")
        # The second reader could not read the pay, so a second look by it can settle it.
        second = CallableAdapter(
            lambda *_: {"basic_pay": raw(value=None, status="cannot_verify")}, "adaption", "deepseek-v4.1-flash-1017",
        )
        return DocumentReaderPipeline(*recording((first, second))).read(path).to_dict()

    promise = configured_readers(fake=True).promise
    return CheckReaders(promise, contract, invented=True, agent=hook)


class ServiceTest(unittest.TestCase):
    def post(self, checks, **options):
        with running(checks, **options) as server:
            status, body, _ = request(server, parts=PARTS)
        self.assertEqual(status, 200, body)
        return body

    def contract_fact(self, result, name="basic_pay"):
        return next(row for row in result["facts"] if row["fact"] == name)["contract"]

    def hook(self, planner, build=invented_agent):
        second = Fake(answer(raw(value=1500)))
        return live_hook(lambda: build(planner, second=second))

    def test_a_settled_fact_reaches_the_response_with_its_trace(self):
        planner = Fake(steps=[("reread_line", {"reader": "second"})])
        result = self.post(readers(self.hook(planner)))
        self.assertEqual(self.contract_fact(result)["status"], "read")
        self.assertEqual(self.contract_fact(result)["value"], 1500)
        self.assertEqual(result["agent_trace"][0]["status"], "read")

    def test_the_service_itself_takes_no_second_look(self):
        planner = Fake(steps=[("reread_line", {"reader": "second"})])
        with patch("agent.models._post", side_effect=AssertionError("no provider calls")):
            result = self.post(readers(self.hook(planner, build=agent)))
        self.assertEqual(planner.offered, [])
        self.assertEqual(self.contract_fact(result)["status"], "cannot_verify")
        self.assertNotIn("agent_trace", result)
        self.assertIn("basic_pay", [item["fact"] for item in result["next_steps"]])

    def test_only_with_the_agent_is_the_comparison_asked_for_more_steps(self):
        with patch("agent.next_steps.complete", side_effect=lambda steps, result: steps) as complete:
            self.post(readers(None))
            complete.assert_not_called()
            self.post(readers(self.hook(Fake(), build=agent)))
        steps, compared = complete.call_args.args
        self.assertIn("basic_pay", [item["fact"] for item in steps])
        self.assertEqual(len(compared["facts"]), 11)

    def test_without_the_agent_the_response_has_no_new_field(self):
        result = self.post(readers(None))
        self.assertNotIn("agent_trace", result)
        self.assertNotIn("next_steps", result)
        self.assertEqual(self.contract_fact(result)["status"], "cannot_verify")

    def test_fixture_mode_shows_the_invented_step_and_calls_nothing(self):
        with patch("agent.models._post", side_effect=AssertionError("no provider calls")):
            plain = self.post(configured_readers(fake=True))
            traced = self.post(configured_readers(fake=True, agent=True))
        self.assertNotIn("agent_trace", plain)
        self.assertNotIn("next_steps", plain)
        self.assertEqual(traced.pop("agent_trace")[0]["fact"], "probation_days")
        self.assertEqual([item["fact"] for item in traced.pop("next_steps")], ["probation_days"])
        self.assertEqual(self.contract_fact(traced, "probation_days")["status"], "cannot_verify")
        for result in (plain, traced):
            result.pop("id")
            result["facts"] = [row for row in result["facts"] if row["fact"] != "probation_days"]
        self.assertEqual(plain, traced)


if __name__ == "__main__":
    unittest.main()
