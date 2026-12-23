"""Offline: the whole-product command against invented models. Nothing is sent."""

from __future__ import annotations

import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import urllib.request
from urllib.response import addinfourl

from api import product_test as tool
from api.formats import FACT_NAMES
from api.test_live_readers import fake_models

ADAPTION = "https://api.prod.adaptionlabs.ai/api/v1/chat/completions"
INVENTED_KEYS = {"GEMINI_API_KEY": "invented", "ADAPTION_API_KEY": "invented"}


def provider(replies: list, seen: list):
    """Stands where urllib would connect. A test that reaches the network fails instead."""
    def open_(_director, fullurl, data=None, timeout=None):
        url = fullurl if isinstance(fullurl, str) else fullurl.full_url
        seen.append(url)
        reply = replies.pop(0) if replies else URLError("invented: not reachable")
        if isinstance(reply, BaseException):
            raise reply
        return addinfourl(io.BytesIO(json.dumps(reply).encode()), {}, url, 200)

    return open_


def send(model: str = "qwen3.5-397b") -> bytes:
    request = urllib.request.Request(ADAPTION, data=json.dumps({"model": model}).encode(), method="POST")
    with urllib.request.urlopen(request) as response:
        return response.read()


class MeterTests(unittest.TestCase):
    def test_counts_the_credits_of_a_reply_and_passes_it_on_unchanged(self):
        reply = {"usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0}}
        meter = tool.Meter()
        with patch.object(urllib.request.OpenerDirector, "open", provider([reply], [])), meter.installed():
            self.assertEqual(json.loads(send()), reply)
        self.assertEqual([(c.service, c.model, c.outcome) for c in meter.calls], [("adaption", "qwen3.5-397b", "ok")])
        self.assertAlmostEqual(meter.credits, 0.55)

    def test_stops_at_the_credit_limit_and_sends_nothing_more(self):
        replies = [{"usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0}}] * 5
        seen: list = []
        meter = tool.Meter(max_credits=1.0)
        with patch.object(urllib.request.OpenerDirector, "open", provider(replies, seen)), meter.installed():
            send()
            send()
            with self.assertRaises(tool.LimitReached):
                send()
        self.assertTrue(meter.stopped)
        self.assertEqual(len(seen), 2)

    def test_stops_at_the_call_limit(self):
        seen: list = []
        meter = tool.Meter(max_calls=1)
        with patch.object(urllib.request.OpenerDirector, "open", provider([{}, {}], seen)), meter.installed():
            send()
            with self.assertRaises(tool.LimitReached):
                send()
        self.assertEqual(len(seen), 1)

    def test_a_refused_call_costs_nothing_and_a_lost_one_is_assumed_paid(self):
        replies = [HTTPError(ADAPTION, 429, "invented", {}, None), TimeoutError()]
        meter = tool.Meter()
        with patch.object(urllib.request.OpenerDirector, "open", provider(replies, [])), meter.installed():
            for error in (HTTPError, TimeoutError):
                with self.assertRaises(error):
                    send()
        self.assertEqual([c.credits for c in meter.calls], [0.0, tool.ASSUMED_CREDITS])

    def test_once_stopped_nothing_goes_out_to_any_service(self):
        dear = {"usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0}}
        seen: list = []
        meter = tool.Meter(max_credits=0.5)
        with patch.object(urllib.request.OpenerDirector, "open", provider([dear, {}, {}, {}], seen)), \
                meter.installed():
            send()
            with self.assertRaises(tool.LimitReached):
                send()
            # Gemini and Kariaa cost no credits, and are still not asked.
            for url in ("https://generativelanguage.googleapis.com/v1beta/models/x:generateContent",
                        "https://kariaa.example/search"):
                with self.assertRaises(tool.LimitReached):
                    urllib.request.urlopen(urllib.request.Request(url, data=b"{}", method="POST"))
            # A call that was running ends refused and frees its share: still stopped.
            with meter._changed:
                meter.calls[0].credits = 0.0
            with self.assertRaises(tool.LimitReached):
                send()
        self.assertEqual(len(seen), 1)

    def test_urllib_is_put_back(self):
        before = urllib.request.OpenerDirector.open
        with tool.Meter().installed():
            self.assertIsNot(urllib.request.OpenerDirector.open, before)
        self.assertIs(urllib.request.OpenerDirector.open, before)


class ReportTests(unittest.TestCase):
    def test_a_confident_wrong_value_is_found_and_printed_first(self):
        promise, contract = tool.truth(1)
        rows = [{"fact": name, "promise": dict(promise[name]), "contract": dict(contract[name])} for name in FACT_NAMES]
        right = tool.judge_check(1, {"facts": rows}, "invented step")
        self.assertEqual((right.ok, right.wrong), (True, []))
        pay = next(row for row in rows if row["fact"] == "basic_pay")
        pay["contract"] = {"status": "read", "value": 999999, "unit": "SAR/month"}
        outcome = tool.judge_check(1, {"facts": rows}, "invented step")
        self.assertEqual(len(outcome.wrong), 1)
        text = tool.report([tool.Result("invented step", "FAIL", outcome.detail, wrong=outcome.wrong)], [], None)
        self.assertLess(text.index("basic_pay"), text.index("The real services"))
        self.assertNotIn("999999", text)


    def test_a_worked_out_total_is_reported_unless_the_documents_bear_it_out(self):
        promise, contract = tool.truth(1)
        rows = [{"fact": name, "promise": dict(promise[name]), "contract": dict(contract[name])} for name in FACT_NAMES]
        total = next(row for row in rows if row["fact"] == "total_pay")
        total["contract"] = {"status": "read", "value": 999999, "unit": "SAR/month", "worked_out": True}
        for answer, wrong in (("adds up: x", 0), ("DOES NOT ADD UP: x", 1), ("cannot be checked: x", 1)):
            with self.subTest(answer), patch.object(tool, "check_sum", return_value=answer):
                self.assertEqual(len(tool.judge_check(1, {"facts": rows}, "invented step").wrong), wrong)

    def test_a_brief_without_its_warning_signs_or_invented_mark_is_reported(self):
        case = tool.samples.cases()[tool.CASE_ID]
        line = lambda *ids: {"ids": [f"case:{case['id']}", *ids]}
        sections = {
            "key_changes": [line(f"fact:{row['fact']}") for row in case["facts"] if row["status"] == "changed"],
            "warning_signs": [line(f"fact:{sign['fact']}") for sign in case["warnings"]],
        }
        good = {"status": "draft", "invented": True, "sections": sections, "run": {"outcome": "code_only"}}

        def outcome(reply):
            with patch.object(tool, "ask", return_value=(200, reply)):
                return tool.case_brief(0, model_expected=False)

        self.assertEqual((outcome(good).ok, outcome(good).wrong), (True, []))
        for label, reply in (
            ("a sign left out", {**good, "sections": {**sections, "warning_signs": sections["warning_signs"][1:]}}),
            ("a sign added", {**good, "sections": {**sections, "warning_signs": [
                *sections["warning_signs"], line("fact:job_title")]}}),
            ("not marked invented", {**good, "invented": False}),
        ):
            with self.subTest(label):
                self.assertEqual(len(outcome(reply).wrong), 1)


class WholeRunTests(unittest.TestCase):
    def test_every_bad_day_gives_a_clear_answer(self):
        seen: list = []
        with patch.object(urllib.request.OpenerDirector, "open", provider([], seen)), redirect_stdout(io.StringIO()), \
                redirect_stderr(io.StringIO()):
            results = tool.run_bad_days()
        self.assertEqual([(r.name, r.detail) for r in results if r.verdict != "PASS"], [])
        self.assertEqual(len(results), 19)
        self.assertEqual(seen, [], "a faked day sent something")

    def test_a_live_run_goes_through_every_step(self):
        """Invented readers that state nothing, and no other service reachable."""
        meter = tool.Meter()
        with fake_models(backup=False), patch.dict(os.environ, INVENTED_KEYS), \
                patch.object(urllib.request.OpenerDirector, "open", provider([], [])), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), meter.installed():
            results = tool.run_live(meter)
        verdicts = {r.name: r.verdict for r in results}
        self.assertEqual(len(results), 9)
        self.assertEqual(verdicts["health"], "PASS")
        checks = [r for r in results if r.name.startswith("contract check")]
        self.assertEqual(len(checks), 4)
        for result in checks:  # "not stated" for a term the document states is wrong, and confidently so
            self.assertTrue(result.wrong, result.detail)
        for name in ("message check, typed", "message check, picture", "similar jobs", "case brief"):
            self.assertEqual(verdicts[name], "FAIL", name)
        self.assertFalse(any("the step broke" in r.detail for r in results), [r.detail for r in results])


if __name__ == "__main__":
    unittest.main()
