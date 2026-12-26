"""Offline unit and HTTP fixture tests for Kariaa pay and similar-jobs check (#12)."""

from __future__ import annotations

from contextlib import contextmanager
import json
import math
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.check_server import DEFAULT_ORIGIN, CheckServer
from api.job_market import (
    JOB_MARKET_PATH,
    SEARCH_TIMEOUT_SECONDS,
    TIMEOUT_SECONDS,
    JobMarket,
    JobMarketInputError,
    Query,
    compare_pay,
    kariaa_tool,
    parse_request,
    same_job,
    select_jobs,
)
from api.reading_service import configured_readers
from api.scam_check import KARIAA_TIMEOUT_SECONDS, KariaaSignal, UpstreamUnavailable, _json_rpc


def _json_bytes(payload: object) -> bytes:
    return json.dumps(payload).encode("utf-8")


def _estimate(
    *,
    postings: int = 4,
    links: list[dict] | None = None,
    low: float | None = 2500,
    high: float | None = 3500,
    currency: str | None = "AED",
    period: str | None = "month",
    scope: str | None = "Dubai, United Arab Emirates",
) -> dict:
    default_links = [
        {
            "title": f"Driver {i}",
            "company": f"Invented Co {i}",
            "place": "Dubai, United Arab Emirates",
            "pay": "AED 3,000/month",
            "url": f"https://example.com/driver-{i}",
        }
        for i in range(1, 5)
    ]
    return {
        "listings_found": postings,
        "links": default_links if links is None else links,
        "scope": scope,
        "currency": currency,
        "period": period,
        "low": low,
        "high": high,
    }


def _query(**overrides) -> Query:
    data = {
        "job_title": "Driver",
        "country": "AE",
        "city": "Dubai",
        "monthly_pay": 2200.0,
        "currency": "AED",
    }
    data.update(overrides)
    return Query(**data)


class TitleAndFilterTests(unittest.TestCase):
    def test_same_job_drops_rank_mismatches_and_keeps_valid_variants(self) -> None:
        # Must drop higher/different ranks and unrelated roles.
        for dropped in (
            "Assistant Director of Housekeeping",
            "Executive Housekeeper",
            "Personal Assistant",
            "Logistics Manager",
            "Senior Driver Manager",
            "Trainee Electrician",
        ):
            with self.subTest(dropped=dropped):
                wanted = "Housekeeper" if "House" in dropped else "Driver"
                self.assertFalse(same_job(wanted, dropped))

        # Must keep valid plain variants.
        for kept in (
            "Driver (Bus)",
            "Light Vehicle Driver",
            "Experienced Driver required for hotel",
            "Driver - Urgent",
            "Driver II",
            "Housekeepers needed",
        ):
            with self.subTest(kept=kept):
                wanted = "Housekeeper" if "House" in kept else "Driver"
                self.assertTrue(same_job(wanted, kept))

    def test_select_jobs_filters_place_remote_duplicates_and_caps_at_five(self) -> None:
        listings = [
            {
                "job_id": f"ok-{i}",
                "title": "Driver (Bus)",
                "company": f"Co {i}",
                "location": "Dubai, UAE",
                "posted": "2026-12-01",
                "url": f"https://example.com/ok-{i}",
                "pay": "AED 3,000/month",
            }
            for i in range(6)
        ] + [
            # Duplicate URL -> dropped.
            {
                "job_id": "dup",
                "title": "Driver",
                "location": "Dubai, UAE",
                "url": "https://example.com/ok-0",
            },
            # Remote -> dropped.
            {
                "job_id": "rem-loc",
                "title": "Driver",
                "location": "Remote, UAE",
                "url": "https://example.com/rem-1",
            },
            {
                "job_id": "rem-type",
                "title": "Driver",
                "location": "Dubai, UAE",
                "work_type": "Remote",
                "url": "https://example.com/rem-2",
            },
            # Wrong country -> dropped.
            {
                "job_id": "wrong-country",
                "title": "Driver",
                "location": "Doha, Qatar",
                "url": "https://example.com/qa-1",
            },
            # Unrelated title -> dropped.
            {
                "job_id": "unrelated",
                "title": "Personal Assistant",
                "location": "Dubai, UAE",
                "url": "https://example.com/pa-1",
            },
            # City-only match allowed when city is specified.
            {
                "job_id": "city-only",
                "title": "Driver",
                "location": "Dubai",
                "posted": "not-a-date",
                "url": "https://example.com/city-only",
            },
        ]
        kept, dropped = select_jobs(_query(), listings)
        self.assertEqual(len(kept), 5)
        self.assertEqual(dropped, 5)
        self.assertTrue(all(job["title"] == "Driver (Bus)" for job in kept))

        kept_city, _ = select_jobs(_query(), listings[-1:])
        self.assertEqual(len(kept_city), 1)
        self.assertIsNone(kept_city[0]["posted"])


class InputAndComparisonTests(unittest.TestCase):
    def test_parse_request_refuses_bad_media_size_unknown_fields_and_invalid_values(self) -> None:
        with self.assertRaises(JobMarketInputError) as ctx:
            parse_request(b"{}", "text/plain")
        self.assertEqual(ctx.exception.code, "unsupported_media_type")

        with self.assertRaises(JobMarketInputError) as ctx:
            parse_request(b"x" * 5000, "application/json")
        self.assertEqual(ctx.exception.code, "payload_too_large")

        cases = [
            (b"not-json", "invalid_json"),
            (b"[]", "invalid_json"),
            (_json_bytes({"job_title": "Driver", "country": "AE", "name": "Worker"}), "unexpected_field"),
            (_json_bytes({"job_title": "Driver", "country": "ZZ"}), "unsupported_country"),
            (_json_bytes({"job_title": "Driver", "country": "AE", "city": "Dubai123"}), "invalid_city"),
            (_json_bytes({"job_title": "Driver", "country": "AE", "monthly_pay": True, "currency": "AED"}), "invalid_pay"),
            (_json_bytes({"job_title": "Driver", "country": "AE", "monthly_pay": -10, "currency": "AED"}), "invalid_pay"),
            (_json_bytes({"job_title": "Driver", "country": "AE", "monthly_pay": 2000}), "invalid_currency"),
            (_json_bytes({"job_title": "Driver", "country": "AE", "monthly_pay": 2000, "currency": "AE"}), "invalid_currency"),
            (_json_bytes({"job_title": "Call 9876543210 now", "country": "AE"}), "invalid_job_title"),
            (_json_bytes({"job_title": "www.example.com", "country": "AE"}), "invalid_job_title"),
            (_json_bytes({"job_title": 123, "country": "AE"}), "invalid_job_title"),
        ]
        for body, code in cases:
            with self.subTest(code=code, body=body):
                with self.assertRaises(JobMarketInputError) as err:
                    parse_request(body, "application/json")
                self.assertEqual(err.exception.code, code)

    def test_compare_pay_all_reasons_and_ranges(self) -> None:
        self.assertEqual(compare_pay(_query(), None)["status"], "could_not_check")
        self.assertEqual(compare_pay(_query(), _estimate(postings=2))["reason"], "too_few_listings")
        self.assertEqual(compare_pay(_query(), _estimate(postings=4, links=[]))["reason"], "too_few_links")

        mixed = _estimate(links=[
            {"title": "Driver", "url": "https://example.com/1"},
            {"title": "Driver", "url": "https://example.com/2"},
            {"title": "Personal Assistant", "url": "https://example.com/3"},
        ])
        self.assertEqual(compare_pay(_query(), mixed)["reason"], "different_jobs_in_listings")

        self.assertEqual(compare_pay(_query(), _estimate(low=4000, high=3000))["status"], "could_not_check")
        self.assertEqual(compare_pay(_query(), _estimate(low=math.inf))["status"], "could_not_check")
        self.assertEqual(compare_pay(_query(monthly_pay=None, currency=None), _estimate())["reason"], "no_pay_given")
        self.assertEqual(compare_pay(_query(), _estimate(period="year"))["reason"], "period_differs")
        self.assertEqual(compare_pay(_query(currency="SAR"), _estimate(currency="AED"))["reason"], "currency_differs")

        self.assertEqual(compare_pay(_query(monthly_pay=2200), _estimate(low=2500, high=3500))["status"], "below_typical_range")
        self.assertEqual(compare_pay(_query(monthly_pay=3000), _estimate(low=2500, high=3500))["status"], "within_typical_range")
        self.assertEqual(compare_pay(_query(monthly_pay=4000), _estimate(low=2500, high=3500))["status"], "above_typical_range")


class JobMarketFlowAndEndpointTests(unittest.TestCase):
    def test_hindi_or_arabic_title_sends_nothing_to_kariaa(self) -> None:
        market = JobMarket(
            call=lambda *_args: self.fail("Kariaa should not be called"),
            check_post=lambda _text: self.fail("check_post should not be called"),
        )
        try:
            for title in ("ड्राइवर", "سائق", ""):
                with self.subTest(title=title):
                    res = market.lookup(_json_bytes({"job_title": title, "country": "AE"}), "application/json")
                    self.assertIsNone(res["sent_to_kariaa"])
                    self.assertEqual(res["pay"]["reason"], "no_english_job_title")
                    self.assertEqual(res["notices"][0]["code"], "nothing_sent")
        finally:
            market.close()

    def test_only_a_real_true_json_boolean_is_consent(self) -> None:
        self.assertTrue(parse_request(_json_bytes({"job_title": "Driver", "country": "AE", "consent": True}), "application/json").consent)
        for raw_consent in (None, False, "true", "false", "yes", 1, 0, [], {}):
            payload: dict[str, object] = {"job_title": "Driver", "country": "AE"}
            if raw_consent is not None:
                payload["consent"] = raw_consent
            with self.subTest(payload=payload):
                self.assertFalse(parse_request(_json_bytes(payload), "application/json").consent)
        self.assertFalse(parse_request(_json_bytes({"job_title": "Driver", "country": "AE", "consent": None}), "application/json").consent)

    def test_without_consent_calls_no_kariaa_and_returns_normal_result(self) -> None:
        calls: list[tuple[str, object]] = []

        def fail_if_called(name: str, args: object) -> dict:
            calls.append((name, args))
            self.fail("Kariaa should not be called without consent")

        def fail_check_post(text: str) -> list:
            calls.append(("check_post", text))
            self.fail("check_post should not be called without consent")

        market = JobMarket(call=fail_if_called, check_post=fail_check_post)
        try:
            cases: list[dict[str, object]] = [
                {"job_title": "Driver", "country": "AE"},
                {"job_title": "Driver", "country": "AE", "consent": False},
                {"job_title": "Driver", "country": "AE", "consent": "true"},
                {"job_title": "Driver", "country": "AE", "consent": 1},
                {"job_title": "Driver", "country": "AE", "consent": None},
            ]
            for payload in cases:
                with self.subTest(payload=payload):
                    res = market.lookup(_json_bytes(payload), "application/json")
                    self.assertEqual(calls, [])
                    self.assertFalse(res["invented"])
                    self.assertIsNone(res["sent_to_kariaa"])
                    self.assertEqual(res["pay"]["status"], "not_enough_data")
                    self.assertEqual(res["pay"]["reason"], "consent_needed")
                    self.assertIsNone(res["pay"]["range"])
                    self.assertEqual(res["jobs"], {"status": "not_enough_data", "items": [], "dropped": None, "more_pending": False})
                    notice_codes = [notice["code"] for notice in res["notices"]]
                    self.assertIn("nothing_sent", notice_codes)
                    self.assertIn("consent_needed", notice_codes)
                    nothing_sent = next(notice for notice in res["notices"] if notice["code"] == "nothing_sent")
                    self.assertEqual(nothing_sent["en"], "Nothing was sent to Kariaa.")
        finally:
            market.close()

    def test_cache_does_not_answer_without_consent(self) -> None:
        calls: list[tuple[str, dict]] = []

        def fake_call(name: str, args: dict) -> dict:
            calls.append((name, dict(args)))
            if name == "estimate_pay":
                return {
                    "postings": 3, "typical_low": 2500, "typical_high": 3500,
                    "currency": "AED", "period": "month", "scope": "Dubai, United Arab Emirates",
                    "examples": [
                        {"title": "Driver", "url": f"https://example.com/{i}", "location": "Dubai, UAE"}
                        for i in range(3)
                    ],
                }
            if name == "search_jobs":
                return {
                    "more_pending": False,
                    "jobs": [{
                        "job_id": "j1", "title": "Driver", "company": "Invented Co",
                        "location": "Dubai, UAE", "url": "https://example.com/j1", "posted": "2026-12-01",
                    }],
                }
            return {"description": "Driver role in Dubai with standard hours and monthly salary paid by bank transfer."}

        market = JobMarket(call=fake_call, check_post=lambda _text: [])
        try:
            base = {
                "job_title": "Driver", "country": "AE", "city": "Dubai",
                "monthly_pay": 2200, "currency": "AED",
            }
            warmed = market.lookup(_json_bytes({**base, "consent": True}), "application/json")
            self.assertEqual(warmed["pay"]["status"], "below_typical_range")
            calls_after_warm = len(calls)

            for no_consent in (base, {**base, "consent": False}, {**base, "consent": "true"}, {**base, "consent": 1}):
                with self.subTest(payload=no_consent):
                    res = market.lookup(_json_bytes(no_consent), "application/json")
                    self.assertIsNone(res["sent_to_kariaa"])
                    self.assertEqual(res["pay"]["status"], "not_enough_data")
                    self.assertEqual(res["pay"]["reason"], "consent_needed")
                    self.assertIsNone(res["pay"]["range"])
                    self.assertEqual(res["jobs"]["items"], [])
                    self.assertIn("nothing_sent", [n["code"] for n in res["notices"]])
                    self.assertEqual(len(calls), calls_after_warm)

            cached = market.lookup(_json_bytes({**base, "consent": True}), "application/json")
            self.assertEqual(cached["pay"]["status"], "below_typical_range")
            self.assertEqual(len(calls), calls_after_warm)
        finally:
            market.close()

    def test_only_role_and_location_sent_plus_cache_and_failure_handling(self) -> None:
        calls: list[tuple[str, dict]] = []

        def fake_call(name: str, args: dict) -> dict:
            calls.append((name, dict(args)))
            if name == "estimate_pay":
                return {
                    "postings": 3, "typical_low": 2500, "typical_high": 3500,
                    "currency": "AED", "period": "month", "scope": "Dubai, United Arab Emirates",
                    "examples": [
                        {"title": "Driver", "url": f"https://example.com/{i}", "location": "Dubai, UAE"}
                        for i in range(3)
                    ],
                }
            if name == "search_jobs":
                return {
                    "more_pending": False,
                    "jobs": [{
                        "job_id": "j1", "title": "Driver", "company": "Invented Co",
                        "location": "Dubai, UAE", "url": "https://example.com/j1", "posted": "2026-12-01",
                    }],
                }
            return {"description": "Driver role in Dubai. Please pay Rs 50000 visa fee upfront before travel."}

        market = JobMarket(
            call=fake_call,
            check_post=lambda _text: [KariaaSignal("upfront_fee", "high", "pay Rs 50000 visa fee upfront")],
        )
        try:
            body = _json_bytes({
                "job_title": "Driver", "country": "AE", "city": "Dubai",
                "monthly_pay": 2200, "currency": "AED", "consent": True,
            })
            first = market.lookup(body, "application/json")
            self.assertEqual(first["sent_to_kariaa"], {"role": "Driver", "location": "Dubai, United Arab Emirates"})
            self.assertEqual(
                [notice["code"] for notice in first["notices"]],
                ["sent", "advertised_pay", "jobs_not_checked", "no_signs_is_not_proof"],
            )
            self.assertEqual(first["pay"]["status"], "below_typical_range")
            self.assertEqual(first["jobs"]["items"][0]["post_check"]["status"], "signs_found")
            self.assertNotIn("job_id", first["jobs"]["items"][0])

            # Only role and location leave the service for estimate_pay and search_jobs.
            for name, args in calls:
                if name == "estimate_pay":
                    self.assertEqual(set(args), {"role", "location"})
                elif name == "search_jobs":
                    self.assertEqual(set(args), {"role", "location", "limit"})

            # Second identical lookup hits the 10-minute cache.
            count_before = len(calls)
            second = market.lookup(body, "application/json")
            self.assertEqual(len(calls), count_before)
            self.assertEqual(second["pay"]["status"], "below_typical_range")
        finally:
            market.close()

        # Failure and timeout return could_not_check cleanly.
        def failing_call(_name: str, _args: dict) -> dict:
            raise UpstreamUnavailable

        failing_market = JobMarket(call=failing_call)
        try:
            res = failing_market.lookup(_json_bytes({"job_title": "Driver", "country": "AE", "consent": True}), "application/json")
            self.assertEqual(res["pay"]["status"], "could_not_check")
            self.assertEqual(res["jobs"]["status"], "could_not_check")
        finally:
            failing_market.close()

        gate = Event()

        def slow_call(_name: str, _args: dict) -> dict:
            gate.wait(timeout=1.0)
            return {}

        slow_market = JobMarket(call=slow_call, timeout=0.05)
        try:
            res = slow_market.lookup(_json_bytes({"job_title": "Driver", "country": "AE", "consent": True}), "application/json")
            self.assertEqual(res["pay"]["status"], "could_not_check")
            self.assertEqual(res["jobs"]["status"], "could_not_check")
        finally:
            gate.set()
            slow_market.close()

    @contextmanager
    def _server(self):
        with patch.dict("os.environ", {"SAMEDEAL_FAKE_JOB_MARKET": "1"}):
            with CheckServer(("127.0.0.1", 0), configured_readers(fake=True), frozenset({DEFAULT_ORIGIN})) as server:
                thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
                thread.start()
                try:
                    yield server
                finally:
                    server.shutdown()
                    thread.join()

    def test_http_endpoint_fixture_mode_and_error_handling(self) -> None:
        with self._server() as server:
            req = Request(
                f"http://127.0.0.1:{server.server_port}{JOB_MARKET_PATH}",
                data=_json_bytes({
                    "job_title": "Driver", "country": "AE", "city": "Dubai",
                    "monthly_pay": 2200, "currency": "AED",
                }),
                headers={"Content-Type": "application/json", "Origin": DEFAULT_ORIGIN},
                method="POST",
            )
            with urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers["Cache-Control"], "no-store")
                self.assertEqual(resp.headers["Access-Control-Allow-Origin"], DEFAULT_ORIGIN)
                payload = json.loads(resp.read())
            self.assertTrue(payload["invented"])
            self.assertIsNone(payload["sent_to_kariaa"])
            self.assertEqual(
                [notice["code"] for notice in payload["notices"]],
                ["nothing_sent", "advertised_pay", "jobs_not_checked", "no_signs_is_not_proof"],
            )
            self.assertEqual(payload["pay"]["status"], "below_typical_range")
            self.assertEqual(len(payload["jobs"]["items"]), 3)

            # Demo mode with consent=True still sends nothing and says so.
            demo_consent_req = Request(
                f"http://127.0.0.1:{server.server_port}{JOB_MARKET_PATH}",
                data=_json_bytes({
                    "job_title": "Driver", "country": "AE", "city": "Dubai",
                    "monthly_pay": 2200, "currency": "AED", "consent": True,
                }),
                headers={"Content-Type": "application/json", "Origin": DEFAULT_ORIGIN},
                method="POST",
            )
            with urlopen(demo_consent_req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                demo_consent_payload = json.loads(resp.read())
            self.assertTrue(demo_consent_payload["invented"])
            self.assertIsNone(demo_consent_payload["sent_to_kariaa"])
            self.assertEqual(
                [notice["code"] for notice in demo_consent_payload["notices"]],
                ["nothing_sent", "advertised_pay", "jobs_not_checked", "no_signs_is_not_proof"],
            )
            self.assertEqual(demo_consent_payload["pay"]["status"], "below_typical_range")
            self.assertEqual(len(demo_consent_payload["jobs"]["items"]), 3)

            bad_req = Request(
                f"http://127.0.0.1:{server.server_port}{JOB_MARKET_PATH}",
                data=_json_bytes({"job_title": "Driver", "country": "AE", "extra": "nope"}),
                headers={"Content-Type": "application/json", "Origin": DEFAULT_ORIGIN},
                method="POST",
            )
            with self.assertRaises(HTTPError) as err:
                urlopen(bad_req, timeout=5)
            with err.exception:
                self.assertEqual(err.exception.code, 400)
                self.assertEqual(json.loads(err.exception.read()), {"error": "unexpected_field"})

            # Live mode without consent returns 200 (not an error) and never calls Kariaa.
            live_calls: list[tuple[str, object]] = []

            def fail_live(name: str, args: object) -> dict:
                live_calls.append((name, args))
                self.fail("Kariaa should not be called without consent")

            def fail_live_post(text: str) -> list:
                live_calls.append(("check_post", text))
                self.fail("check_post should not be called without consent")

            server.job_market.close()
            server.job_market = JobMarket(call=fail_live, check_post=fail_live_post)
            no_consent_req = Request(
                f"http://127.0.0.1:{server.server_port}{JOB_MARKET_PATH}",
                data=_json_bytes({"job_title": "Driver", "country": "AE", "city": "Dubai"}),
                headers={"Content-Type": "application/json", "Origin": DEFAULT_ORIGIN},
                method="POST",
            )
            with urlopen(no_consent_req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                payload = json.loads(resp.read())
            self.assertEqual(live_calls, [])
            self.assertFalse(payload["invented"])
            self.assertIsNone(payload["sent_to_kariaa"])
            self.assertEqual(payload["pay"]["status"], "not_enough_data")
            self.assertEqual(payload["pay"]["reason"], "consent_needed")
            self.assertIn("nothing_sent", [n["code"] for n in payload["notices"]])

    def test_search_jobs_uses_longer_timeout_and_kariaa_key_header(self) -> None:
        self.assertEqual(KARIAA_TIMEOUT_SECONDS, 5)
        self.assertGreaterEqual(SEARCH_TIMEOUT_SECONDS, 20)
        self.assertGreater(TIMEOUT_SECONDS, SEARCH_TIMEOUT_SECONDS)

        seen_calls: list[tuple[str, float]] = []

        def fake_rpc(payload: dict, *, session_id=None, allow_empty=False, timeout=KARIAA_TIMEOUT_SECONDS):
            seen_calls.append((payload["params"]["name"], timeout))
            return ({"result": {"structuredContent": {"jobs": []}}}, None)

        with patch("api.job_market._json_rpc", side_effect=fake_rpc):
            kariaa_tool("search_jobs", {"role": "Driver", "location": "Dubai, United Arab Emirates", "limit": 20})
            kariaa_tool("estimate_pay", {"role": "Driver", "location": "Dubai, United Arab Emirates"})
            kariaa_tool("get_job", {"job_id": "j1"})
        self.assertEqual(seen_calls, [
            ("search_jobs", SEARCH_TIMEOUT_SECONDS),
            ("estimate_pay", KARIAA_TIMEOUT_SECONDS),
            ("get_job", KARIAA_TIMEOUT_SECONDS),
        ])

        class FakeReply:
            headers: dict[str, str] = {}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, _limit: int = -1) -> bytes:
                return b'{"result":{"structuredContent":{"jobs":[]}}}'

        sent_headers: list[tuple[dict[str, str], float]] = []

        def fake_urlopen(req: Request, timeout: float):
            sent_headers.append(({k.lower(): v for k, v in req.header_items()}, timeout))
            return FakeReply()

        with patch("reader.env.get_backend_api_key", return_value="kra_invented_test_key"), \
                patch("api.scam_check.urlopen", side_effect=fake_urlopen):
            _json_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search_jobs", "arguments": {}}}, timeout=SEARCH_TIMEOUT_SECONDS)
        self.assertEqual(sent_headers[-1][0].get("authorization"), "Bearer kra_invented_test_key")
        self.assertEqual(sent_headers[-1][1], SEARCH_TIMEOUT_SECONDS)

        def no_key(_name: str) -> str:
            raise RuntimeError("Missing backend API key")

        with patch("reader.env.get_backend_api_key", side_effect=no_key), \
                patch("api.scam_check.urlopen", side_effect=fake_urlopen):
            _json_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "estimate_pay", "arguments": {}}})
        self.assertNotIn("authorization", sent_headers[-1][0])
        self.assertEqual(sent_headers[-1][1], KARIAA_TIMEOUT_SECONDS)

    def test_search_limit_is_not_retried_and_returns_could_not_check(self) -> None:
        calls: list[dict] = []

        def fake_rpc(payload: dict, *, session_id=None, allow_empty=False, timeout=KARIAA_TIMEOUT_SECONDS):
            calls.append(payload)
            return ({"result": {"isError": True, "structuredContent": {"error": "search_limit", "message": "Search limit reached (10 an hour without a key)"}}}, None)

        market = JobMarket(call=kariaa_tool, check_post=lambda _text: [])
        try:
            with patch("api.job_market._json_rpc", side_effect=fake_rpc):
                res = market.lookup(_json_bytes({"job_title": "Driver", "country": "AE", "consent": True}), "application/json")
        finally:
            market.close()
        # Exactly one estimate_pay call and one search_jobs call — no retry on search_limit.
        self.assertEqual(len(calls), 2)
        self.assertEqual(res["pay"]["status"], "could_not_check")
        self.assertEqual(res["jobs"]["status"], "could_not_check")

    def test_no_company_named_alone_is_not_could_not_check(self) -> None:
        def fake_call(name: str, args: dict) -> dict:
            if name == "estimate_pay":
                return {"postings": 0, "examples": []}
            if name == "search_jobs":
                return {
                    "more_pending": False,
                    "jobs": [
                        {
                            "job_id": "j-missing-co", "title": "Driver", "company": None,
                            "location": "Dubai, UAE", "url": "https://example.com/j-missing-co", "posted": "2026-12-01",
                        },
                        {
                            "job_id": "j-unquoted-sign", "title": "Driver", "company": "Invented Co",
                            "location": "Dubai, UAE", "url": "https://example.com/j-unquoted-sign", "posted": "2026-12-01",
                        },
                    ],
                }
            return {"description": "Driver role in Dubai with standard hours and monthly salary paid by bank transfer."}

        def fake_check_post(_text: str) -> list[KariaaSignal]:
            nonlocal call_idx
            call_idx += 1
            if call_idx == 1:
                return [KariaaSignal("no_company_named", "low", "")]
            return [KariaaSignal("upfront_fee", "high", "line not present in description")]

        call_idx = 0
        market = JobMarket(call=fake_call, check_post=fake_check_post)
        try:
            res = market.lookup(_json_bytes({"job_title": "Driver", "country": "AE", "consent": True}), "application/json")
        finally:
            market.close()
        self.assertEqual(res["jobs"]["items"][0]["post_check"], {"status": "no_signs_found", "signs": []})
        # A real warning sign without a quoted line still fails safe to could_not_check.
        self.assertEqual(res["jobs"]["items"][1]["post_check"], {"status": "could_not_check", "signs": []})


if __name__ == "__main__":
    unittest.main()
