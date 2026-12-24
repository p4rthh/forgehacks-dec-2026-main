"""Offline tests for POST /api/case-brief (#65). Fake models only: no network leaves the machine."""

from __future__ import annotations

from contextlib import contextmanager, redirect_stderr, redirect_stdout
import copy
import io
import json
from http.client import HTTPConnection
from threading import Event, Thread
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.case_brief import CASE_BRIEF_PATH, MAX_BRIEF_BYTES, CaseBriefs, briefs_from_env
from api.check_server import DEFAULT_ORIGIN
from api.limits import DailyCap, Limits, VisitorLimit
from api.reading_service import configured_readers
from api.test_check_server import running
from case_agent import samples, text

RECRUITER = "Zzqx Invented Recruiters"


def sample(case_id: int = 102) -> dict:
    return copy.deepcopy(samples.inputs()[case_id])


def real(case_id: int = 102) -> dict:
    """The shape a saved case of a real person would have: the flag is false. The data is invented."""
    raw = sample(case_id)
    for case in (raw["case"], *raw["matches"]):
        case["invented"] = False
    return raw


class FinishingModel:
    """Says it is finished at once and keeps everything it was sent."""

    def __init__(self) -> None:
        self.seen: list[list[dict]] = []

    def __call__(self, messages, tools):
        self.seen.append(copy.deepcopy(messages))
        return {"role": "assistant", "content": None, "tool_calls": [
            {"id": "1", "type": "function", "function": {"name": "finish", "arguments": "{}"}}]}


def post(server, payload=None, *, body: bytes | None = None, content_type="application/json",
         origin=DEFAULT_ORIGIN, method="POST", extra=None):
    if body is None and payload is not None:
        body = json.dumps(payload).encode()
    headers = {"Content-Type": content_type, **(extra or {})}
    if origin is not None:
        headers["Origin"] = origin
    req = Request(f"http://127.0.0.1:{server.server_port}{CASE_BRIEF_PATH}", data=body,
                  headers=headers, method=method)
    try:
        response = urlopen(req, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        return response.status, json.loads(raw) if raw else None, response.headers


@contextmanager
def serving(model=None, **options):
    options.setdefault("briefs", CaseBriefs(model))
    with running(configured_readers(fake=True), **options) as server:
        yield server


def sentences(brief: dict, language: str = "en") -> str:
    return " ".join(row[language] for rows in brief["sections"].values() for row in rows)


class InventedCaseTests(unittest.TestCase):
    def test_a_stored_invented_case_uses_the_model_and_is_a_draft_in_two_languages(self):
        model = FinishingModel()
        with serving(model) as server:
            status, brief, headers = post(server, sample())
        self.assertEqual(status, 200)
        self.assertTrue(model.seen)
        self.assertEqual((brief["status"], brief["approved_by"], brief["invented"]), ("draft", None, True))
        self.assertEqual(brief["run"]["outcome"], "finished")
        self.assertIn(text.INVENTED[0], brief["notice_en"])
        self.assertIn(text.INVENTED[1], brief["notice_hi"])
        self.assertTrue(sentences(brief, "en") and sentences(brief, "hi"))
        self.assertEqual(headers["Access-Control-Allow-Origin"], DEFAULT_ORIGIN)
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_every_stored_case_is_recognised(self):
        for case_id in samples.cases():
            model = FinishingModel()
            with self.subTest(case=case_id), serving(model) as server:
                status, brief, _ = post(server, sample(case_id))
                self.assertEqual((status, bool(model.seen), brief["run"]["outcome"]), (200, True, "finished"))

    def test_the_fields_of_a_saved_case_are_accepted(self):
        raw = sample()
        raw["case"].update(changedCount=4, warningCount=2, sharedAt="2026-12-15T00:00:00Z")
        model = FinishingModel()
        with serving(model) as server:
            status, _, _ = post(server, raw)
        self.assertEqual((status, bool(model.seen)), (200, True))

    def test_the_model_never_sees_the_recruiter_or_case_ids(self):
        model = FinishingModel()
        with serving(model) as server:
            post(server, sample())
        sent = json.dumps(model.seen)
        for secret in (samples.SHARED_RECRUITER[0], samples.SHARED_RECRUITER[1], '"102"', '"101"'):
            self.assertNotIn(secret, sent)


class RealCaseTests(unittest.TestCase):
    """A case code does not know to be invented never reaches a model or any outside service."""

    def assert_code_only(self, raw: dict) -> dict:
        model, search_calls = FinishingModel(), []
        briefs = CaseBriefs(model, lambda query: search_calls.append(query) or [])
        with patch("urllib.request.urlopen", side_effect=AssertionError("an outside call")) as outside:
            brief = briefs.brief(raw)
        self.assertEqual((model.seen, search_calls, outside.call_count), ([], [], 0))
        self.assertEqual((brief["run"]["outcome"], brief["run"]["steps"]), ("code_only", 0))
        self.assertEqual(brief["status"], "draft")
        return brief

    def test_a_real_case_is_written_by_code_alone_and_not_called_invented(self):
        brief = self.assert_code_only(real())
        self.assertFalse(brief["invented"])
        self.assertNotIn(text.INVENTED[0], brief["notice_en"])
        self.assertNotIn(text.INVENTED[1], brief["notice_hi"])
        self.assertIn(text.NOTICE[0], brief["notice_en"])
        self.assertEqual(brief["stats"]["by_agent"], 0)
        self.assertTrue(brief["sections"]["warning_signs"])

    def test_over_http_too(self):
        model = FinishingModel()
        with serving(model) as server:
            status, brief, _ = post(server, real())
        self.assertEqual((status, model.seen, brief["run"]["outcome"]), (200, [], "code_only"))

    def test_saying_invented_is_not_enough(self):
        changed = sample()
        side = next(row for row in changed["case"]["facts"] if row["fact"] == "basic_pay")["contract"]
        side["value"] = 1199
        brief = self.assert_code_only(changed)
        # Code cannot tell that it is invented, so it does not say so.
        self.assertFalse(brief["invented"])
        self.assertNotIn(text.INVENTED[0], brief["notice_en"])
        self.assertNotIn(text.INVENTED[1], brief["notice_hi"])

    def test_one_unknown_or_real_related_case_keeps_the_model_out(self):
        unknown = sample()
        unknown["matches"][0]["openedOn"] = "2026-12-09"
        self.assert_code_only(unknown)
        mixed = sample()
        mixed["matches"][0]["invented"] = False
        brief = self.assert_code_only(mixed)
        self.assertFalse(brief["invented"])

    def test_another_recruiter_on_a_stored_case_is_not_the_stored_case(self):
        raw = sample()
        raw["case"]["recruiter"] = {"name": RECRUITER, "licence": None}
        self.assert_code_only(raw)


class ShapeTests(unittest.TestCase):
    def test_no_recruiter_given(self):
        raw = real()
        del raw["case"]["recruiter"]
        raw["matches"] = []
        with serving() as server:
            status, brief, _ = post(server, raw)
        self.assertEqual((status, brief["sections"]["pattern"]), (200, []))

    def test_a_related_case_is_a_possible_match_and_the_recruiter_is_never_named(self):
        raw = real()
        for case in (raw["case"], *raw["matches"]):
            case["recruiter"] = {"name": RECRUITER, "licence": ""}
        with serving() as server:
            status, brief, _ = post(server, raw)
        self.assertEqual(status, 200)
        self.assertIn("case:101", [i for row in brief["sections"]["pattern"] for i in row["ids"]])
        self.assertNotIn(RECRUITER, json.dumps(brief, ensure_ascii=False))

    def test_a_case_as_the_web_client_returns_it_with_no_matches_field(self):
        raw = real()
        del raw["matches"]
        with serving() as server:
            self.assertEqual(post(server, raw)[0], 200)


class RefusalTests(unittest.TestCase):
    def assert_refused(self, status: int, code: str, payload=None, **options):
        model = FinishingModel()
        with serving(model) as server:
            got_status, got, _ = post(server, payload, **options)
        self.assertEqual((got_status, got), (status, {"error": code}))
        self.assertEqual(model.seen, [])

    def test_unknown_fields_anywhere(self):
        places = (
            lambda r: r, lambda r: r["case"], lambda r: r["matches"][0], lambda r: r["case"]["recruiter"],
            lambda r: r["case"]["facts"][0], lambda r: r["case"]["facts"][0]["promise"],
            lambda r: r["case"]["warnings"][0],
        )
        for number, place in enumerate(places):
            raw = sample()
            place(raw)["note"] = "x"
            with self.subTest(place=number):
                self.assert_refused(400, "unexpected_field", raw)

    def test_wrong_values(self):
        def bad(change):
            raw = sample()
            change(raw)
            return raw

        cases = {
            "no case": {"matches": []},
            "country": bad(lambda r: r["case"].update(country="IN")),
            "invented missing": bad(lambda r: r["case"].pop("invented")),
            "invented as text": bad(lambda r: r["case"].update(invented="true")),
            "match without the flag": bad(lambda r: r["matches"][0].pop("invented")),
            "facts not a list": bad(lambda r: r["case"].update(facts={})),
            "same id twice": bad(lambda r: r["matches"][0].update(id=102)),
            "too many matches": bad(lambda r: r.update(
                matches=[dict(r["matches"][0], id=1000 + i) for i in range(31)])),
            "too many warnings": bad(lambda r: r["case"].update(warnings=r["case"]["warnings"] * 20)),
            "long recruiter": bad(lambda r: r["case"]["recruiter"].update(name="a" * 1001)),
            "huge number": bad(lambda r: r["case"]["facts"][0]["promise"].update(value=10 ** 400)),
            "count as text": bad(lambda r: r["case"].update(changedCount="4")),
            "negative count": bad(lambda r: r["case"].update(changedCount=-1)),
            "huge count": bad(lambda r: r["case"].update(warningCount=10 ** 9)),
            "long shared date": bad(lambda r: r["case"].update(sharedAt="2" * 41)),
            "list as a source text": bad(lambda r: r["case"]["facts"][0]["promise"].update(source_text=["x"])),
            "long source text": bad(lambda r: r["case"]["facts"][0]["promise"].update(source_text="a" * 1001)),
            "object as a reading": bad(lambda r: r["case"]["facts"][0]["contract"].update(reading_a={"a": 1})),
            "page as text": bad(lambda r: r["case"]["facts"][0]["contract"].update(page="1")),
            "rounding as a list": bad(lambda r: r["case"]["facts"][0].update(currency_rounding=[1])),
            "source as text": bad(lambda r: r["case"]["warnings"][0].update(source="x")),
            "recruiter as a list": bad(lambda r: r["case"].update(recruiter=["x"])),
        }
        for name, raw in cases.items():
            with self.subTest(name):
                self.assert_refused(400, "invalid_case", raw)

    def test_bad_json(self):
        good = json.dumps(sample())
        bodies = {
            "not json": b"{",
            "not utf-8": b'{"case": "\xff"}',
            "a list": b"[]",
            "duplicate key": good.replace('"matches"', '"case": 1, "matches"').encode(),
            "nan": good.replace('"changed"', "NaN", 1).encode(),
            "infinity": good.replace('"changed"', "1e999", 1).encode(),
            "very deep": b'{"case":' + b"[" * 50_000 + b"]" * 50_000 + b"}",
        }
        for name, body in bodies.items():
            with self.subTest(name):
                self.assert_refused(400, "invalid_json", body=body)

    def test_size_type_and_empty(self):
        # Only the length is sent: the service refuses before it reads the body, and Windows would
        # drop the reply if a large body were still arriving.
        with serving() as server:
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            connection.putrequest("POST", CASE_BRIEF_PATH)
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", str(MAX_BRIEF_BYTES + 1))
            connection.endheaders()
            response = connection.getresponse()
            self.assertEqual((response.status, json.loads(response.read())), (413, {"error": "payload_too_large"}))
            connection.close()
        self.assert_refused(415,"unsupported_media_type", sample(), content_type="text/plain")
        self.assert_refused(400, "empty_request", body=b"")

    def test_origin_and_preflight(self):
        self.assert_refused(403, "origin_refused", sample(), origin="https://elsewhere.invalid")
        with serving() as server:
            status, _, headers = post(server, method="OPTIONS", extra={"Access-Control-Request-Method": "POST"})
        self.assertEqual(status, 204)
        self.assertEqual(headers["Access-Control-Allow-Methods"], "POST, OPTIONS")


class LimitTests(unittest.TestCase):
    def test_the_visitor_limit_counts_it(self):
        with serving(limits=Limits(visitors=VisitorLimit(1))) as server:
            self.assertEqual(post(server, sample())[0], 200)
            self.assertEqual(post(server, sample())[:2], (429, {"error": "rate_limited"}))

    def test_briefs_have_a_limit_of_their_own_and_say_when_it_is_reached(self):
        model, checks = FinishingModel(), DailyCap(1)
        with serving(model, limits=Limits(daily=checks, briefs=DailyCap(1))) as server:
            self.assertEqual(post(server, real())[1]["run"]["outcome"], "code_only")
            self.assertEqual(post(server, sample())[1]["run"]["outcome"], "finished")
            calls = len(model.seen)
            # With the day's allowance used up the helper still gets the code-written draft.
            status, brief, _ = post(server, sample())
        self.assertEqual((status, brief["run"]["outcome"], len(model.seen)), (200, "limit_reached", calls))
        self.assertTrue(checks.take(), "a brief used up a contract check")

    def test_only_so_many_model_runs_at_once(self):
        release, started = Event(), Event()

        def slow(messages, tools):
            started.set()
            release.wait(5)
            return FinishingModel()(messages, tools)

        with serving(slow, limits=Limits(concurrent_checks=1)) as server:
            first = Thread(target=post, args=(server, sample()))
            first.start()
            try:
                self.assertTrue(started.wait(5))
                status, brief, _ = post(server, sample())
                self.assertEqual((status, brief["run"]["outcome"]), (200, "limit_reached"))
            finally:
                release.set()
                first.join()
            # The place is given back.
            self.assertEqual(post(server, sample())[1]["run"]["outcome"], "finished")


class TypeTests(unittest.TestCase):
    def test_values_of_the_wrong_kind_are_refused_or_dropped_never_a_server_error(self):
        odd = ({}, {"a": 1}, [], [1], [[{}]], "", "x", 0, -1, True, None)
        fields = [("value", None), ("unit", None), ("status", None), ("fact", None), ("page", None)]
        with serving() as server:
            for row in range(11):
                for key, _ in fields:
                    for value in odd:
                        raw = sample()
                        raw["case"]["facts"][row]["contract"][key] = value
                        status, _, _ = post(server, raw)
                        self.assertIn(status, (200, 400), (row, key, value))

    def test_odd_values_elsewhere(self):
        keys = ("id", "openedOn", "country", "contractLanguage", "status", "facts", "warnings", "recruiter")
        with serving(limits=Limits()) as server:
            for key in keys:
                for value in ({}, [], [None], "", 1.5, True, None, "\ud800"):
                    raw = sample()
                    raw["case"][key] = value
                    with self.subTest(key=key, value=value):
                        self.assertIn(post(server, raw)[0], (200, 400))


class FailureTests(unittest.TestCase):
    def test_a_model_failure_gives_the_code_written_brief(self):
        def broken(messages, tools):
            raise OSError("INVENTED-PROVIDER-DETAIL")

        with serving(broken) as server:
            status, brief, _ = post(server, sample())
        self.assertEqual((status, brief["run"]["outcome"]), (200, "model_failed"))
        self.assertNotIn("INVENTED-PROVIDER-DETAIL", json.dumps(brief))

    def test_a_model_that_never_answers_is_left_behind(self):
        def hanging(messages, tools):
            time.sleep(30)

        with serving(briefs=CaseBriefs(hanging, max_seconds=0.3)) as server:
            status, brief, _ = post(server, sample())
        # Which of the two it is depends on the clock's last few milliseconds.
        self.assertEqual(status, 200)
        self.assertIn(brief["run"]["outcome"], ("time_limit", "model_failed"))
        self.assertTrue(brief["sections"]["key_changes"])

    def test_nothing_is_printed_or_logged(self):
        def broken(messages, tools):
            raise OSError("INVENTED-PROVIDER-DETAIL")

        printed, logged = io.StringIO(), io.StringIO()
        with redirect_stdout(printed), redirect_stderr(logged), serving(broken) as server:
            raw = real()
            raw["case"]["recruiter"] = {"name": RECRUITER, "licence": ""}
            for payload in (raw, sample(), {"case": RECRUITER}):
                post(server, payload)
        # A refused request leaves its route, status and code: nothing from the case or the provider.
        self.assertEqual(
            (printed.getvalue(), logged.getvalue()),
            ("", "request failed: route=/api/case-brief status=400 code=invalid_case\n"),
        )


class EnvironmentTests(unittest.TestCase):
    def test_fixture_mode_and_a_missing_key_have_no_model(self):
        self.assertIsNone(briefs_from_env({"SAMEDEAL_FAKE_READERS": "1", "ADAPTION_API_KEY": "invented"}).model)
        with patch("api.case_brief.get_backend_api_key", side_effect=RuntimeError("Missing backend API key")):
            self.assertIsNone(briefs_from_env({}).model)

    def test_a_key_gives_a_model_and_the_search_only_with_a_dataset(self):
        with patch("api.case_brief.get_backend_api_key", return_value="invented-key"):
            plain = briefs_from_env({})
            hosted = briefs_from_env({"SAMEDEAL_SOURCES_DATASET_ID": "invented-dataset"})
        self.assertIsNotNone(plain.model)
        self.assertIsNone(plain.search)
        self.assertIsNotNone(hosted.search)

    def test_a_server_built_without_one_never_has_a_model(self):
        with running(configured_readers(fake=True)) as server:
            self.assertIsNone(server.briefs.model)


if __name__ == "__main__":
    unittest.main()
