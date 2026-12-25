"""Offline tests for the public-link limits, the health check and the bind address (#11)."""

from dataclasses import replace
from datetime import date
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.check_server import _address
from api.job_market import JOB_MARKET_PATH, JobMarket, _fixture_call
from api.limits import DailyCap, Limits, VisitorLimit, limits_from_env, visitor_key
from api.reading_service import configured_readers
from api.test_check_server import DEFAULT_ORIGIN, MULTIPART, image, multipart, request, running

MULTIPART_HEADERS = {"Content-Type": MULTIPART}


def call(server, path, *, body=None, headers=None, method=None):
    outgoing = {"Origin": DEFAULT_ORIGIN, **(headers or {})}
    req = Request(f"http://127.0.0.1:{server.server_port}{path}", data=body, headers=outgoing, method=method)
    try:
        response = urlopen(req, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.loads(response.read()), response.headers


class VisitorKeyTests(unittest.TestCase):
    def test_only_the_last_entry_of_the_trusted_header_is_read(self):
        self.assertEqual(visitor_key("10.0.0.1", ["1.1.1.1, 203.0.113.7"]), "203.0.113.7")
        self.assertEqual(visitor_key("10.0.0.1", ["1.1.1.1", "203.0.113.8"]), "203.0.113.8")

    def test_the_connection_address_is_used_without_a_usable_header(self):
        self.assertEqual(visitor_key("198.51.100.4", []), "198.51.100.4")
        self.assertEqual(visitor_key("198.51.100.4", ["not an address"]), "198.51.100.4")

    def test_ipv6_counts_by_network_and_mapped_ipv4_by_address(self):
        self.assertEqual(visitor_key("2001:db8:1:2::1", []), visitor_key("2001:db8:1:2:ffff::9", []))
        self.assertNotEqual(visitor_key("2001:db8:1:2::1", []), visitor_key("2001:db8:1:3::1", []))
        self.assertEqual(visitor_key("::ffff:192.0.2.9", []), "192.0.2.9")


class VisitorLimitTests(unittest.TestCase):
    def test_refuses_over_the_limit_then_allows_after_the_window(self):
        now = [0.0]
        limit = VisitorLimit(2, 60, clock=lambda: now[0])
        self.assertEqual([limit.allow("a"), limit.allow("a"), limit.allow("a")], [True, True, False])
        self.assertTrue(limit.allow("b"))
        now[0] = 60.0
        self.assertTrue(limit.allow("a"))

    def test_the_list_of_visitors_stays_bounded(self):
        limit = VisitorLimit(5, 60, clock=lambda: 0.0, max_visitors=20)
        for number in range(500):
            limit.allow(str(number))
        self.assertLessEqual(len(limit._seen), 20)


class DailyCapTests(unittest.TestCase):
    def test_starts_again_on_the_next_day(self):
        day = [date(2026, 12, 22)]
        cap = DailyCap(1, today=lambda: day[0])
        self.assertEqual([cap.take(), cap.take()], [True, False])
        day[0] = date(2026, 12, 23)
        self.assertTrue(cap.take())


class SettingsTests(unittest.TestCase):
    def test_defaults_apply_and_no_header_is_trusted(self):
        limits = limits_from_env({})
        self.assertEqual((limits.visitors.limit, limits.daily.limit, limits.concurrent_checks), (60, 125, 4))
        self.assertIsNone(limits.client_ip_header)

    def test_values_come_from_the_environment(self):
        limits = limits_from_env({
            "SAMEDEAL_VISITOR_LIMIT": "5", "SAMEDEAL_DAILY_LIVE_LIMIT": "0",
            "SAMEDEAL_MAX_CHECKS": "2", "SAMEDEAL_CLIENT_IP_HEADER": "X-Real-IP",
        })
        self.assertEqual((limits.visitors.limit, limits.daily.limit, limits.concurrent_checks), (5, 0, 2))
        self.assertEqual(limits.client_ip_header, "X-Real-IP")

    def test_a_wrong_value_stops_the_service_instead_of_removing_a_limit(self):
        for name, value in (
            ("SAMEDEAL_VISITOR_LIMIT", "0"), ("SAMEDEAL_VISITOR_LIMIT", "lots"),
            ("SAMEDEAL_DAILY_LIVE_LIMIT", "-1"), ("SAMEDEAL_MAX_CHECKS", "0"),
            ("SAMEDEAL_CLIENT_IP_HEADER", "X-Real-IP: 1"),
        ):
            with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                limits_from_env({name: value})

    def test_bind_address_is_loopback_unless_named(self):
        self.assertEqual(_address({}), ("127.0.0.1", 8766))
        self.assertEqual(_address({"SAMEDEAL_CHECK_PORT": "9000"}), ("127.0.0.1", 9000))
        self.assertEqual(_address({"HOST": "0.0.0.0", "PORT": "10000"}), ("0.0.0.0", 10000))


class ServerLimitTests(unittest.TestCase):
    def setUp(self):
        self.fixture = configured_readers(fake=True)
        # The same offline readers, treated as live so their checks are counted.
        self.live = replace(self.fixture, invented=False)
        self.valid = [("promise_text", b"Invented promise"), ("contract_file", image())]

    def test_health_check_answers_without_an_origin_and_without_reading(self):
        def refuse(*_args, **_kwargs):
            self.fail("the health check must not call a reader")

        readers = replace(self.live, promise=refuse, contract=refuse)
        limits = Limits(visitors=VisitorLimit(1), daily=DailyCap(0))
        with running(readers, limits=limits) as server:
            for _ in range(3):
                with urlopen(f"http://127.0.0.1:{server.server_port}/healthz", timeout=5) as response:
                    self.assertEqual((response.status, json.loads(response.read())), (200, {"status": "ok"}))
            self.assertEqual(call(server, "/api/checks")[0], 404)

    def test_a_visitor_over_the_limit_gets_a_code_the_browser_can_read(self):
        with running(self.fixture, limits=Limits(visitors=VisitorLimit(2))) as server:
            statuses = [request(server, parts=self.valid)[0] for _ in range(2)]
            status, body, headers = request(server, parts=self.valid)
        self.assertEqual(statuses, [200, 200])
        self.assertEqual((status, body), (429, {"error": "rate_limited"}))
        self.assertEqual(headers["Access-Control-Allow-Origin"], DEFAULT_ORIGIN)

    def test_a_typed_header_cannot_buy_more_requests(self):
        def send(server, value):
            return request(server, parts=self.valid, headers={"X-Real-IP": value})[0]

        with running(self.fixture, limits=Limits(visitors=VisitorLimit(1))) as server:
            self.assertEqual([send(server, "203.0.113.1"), send(server, "203.0.113.2")], [200, 429])
        trusted = Limits(visitors=VisitorLimit(1), client_ip_header="X-Real-IP")
        with running(self.fixture, limits=trusted) as server:
            self.assertEqual(
                [send(server, "203.0.113.1"), send(server, "203.0.113.2"), send(server, "203.0.113.1")],
                [200, 200, 429],
            )

    def test_daily_cap_counts_only_checks_that_reach_a_reader(self):
        with running(self.live, limits=Limits(daily=DailyCap(1))) as server:
            refused = request(server, parts=[("promise_text", b"Invented"), ("contract_file", b"text")])
            first = request(server, parts=self.valid)
            second = request(server, parts=self.valid)
        self.assertEqual(refused[0], 415)
        self.assertEqual(first[0], 200)
        self.assertEqual((second[0], second[1]), (429, {"error": "daily_limit_reached"}))

    def test_fixture_checks_are_never_counted(self):
        with running(self.fixture, limits=Limits(daily=DailyCap(0))) as server:
            self.assertEqual(request(server, parts=self.valid)[0], 200)

    def test_message_check_counts_only_when_the_message_would_leave(self):
        def send(server, consent):
            body = multipart([("message_text", b"Invented message"), ("consent", consent)])
            return call(server, "/api/message-check", body=body, headers=MULTIPART_HEADERS)[0]

        with patch("api.check_server.check_message", return_value={}), \
                patch.dict("os.environ", {"SAMEDEAL_FAKE_SCAM_CHECK": ""}), \
                running(self.live, limits=Limits(daily=DailyCap(0))) as server:
            self.assertEqual(send(server, b"false"), 200)
            self.assertEqual(send(server, b"true"), 429)

    def test_job_market_counts_only_when_a_title_would_be_sent(self):
        def send(server, title, consent=None):
            payload = {"job_title": title, "country": "AE"}
            if consent is not None:
                payload["consent"] = consent
            body = json.dumps(payload).encode("utf-8")
            return call(server, JOB_MARKET_PATH, body=body, headers={"Content-Type": "application/json"})[0]

        with running(self.live, limits=Limits(daily=DailyCap(0))) as server:
            server.job_market.close()
            server.job_market = JobMarket(_fixture_call, lambda _text: [])
            self.assertEqual(send(server, "ड्राइवर", True), 200)
            self.assertEqual(send(server, "Driver"), 200)
            self.assertEqual(send(server, "Driver", False), 200)
            self.assertEqual(send(server, "Driver", "true"), 200)
            self.assertEqual(send(server, "Driver", 1), 200)
            self.assertEqual(send(server, "Driver", True), 429)


if __name__ == "__main__":
    unittest.main()
