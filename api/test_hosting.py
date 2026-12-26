"""What a host needs of the service: a start-up line, a clean stop, error lines and a HEAD health check."""

from contextlib import redirect_stderr
from http.client import HTTPConnection
import io
import json
import os
import signal
import socket
import subprocess
import sys
from threading import Timer
import unittest
from unittest.mock import patch

from api.check_server import DEFAULT_ORIGIN, _allowed_origins, _startup_line
from api.limits import limits_from_env
from api.reading_service import REPO, CheckReaders, ReaderUnavailable
from api.test_check_server import image, request, running

ORIGINS = frozenset({"https://invented.example"})


def refuse_key(name):
    raise RuntimeError(f"Missing backend API key for {name}")


class StartupLineTests(unittest.TestCase):
    def line(self, environ, key=refuse_key):
        with patch("api.check_server.get_backend_api_key", key), patch.dict(os.environ, {"SAMEDEAL_AGENT": "0"}):
            return _startup_line(("0.0.0.0", 8766), ORIGINS, environ, limits_from_env(environ))

    def test_it_says_what_the_service_was_started_with(self):
        line = self.line({"SAMEDEAL_CLIENT_IP_HEADER": "X-Real-IP", "SAMEDEAL_MAX_CHECKS": "3"})
        for part in (
            "on 0.0.0.0:8766:", "checks=live", "message_check=live", "job_market=live", "agent=off",
            "origins=https://invented.example", "client_ip_header=X-Real-IP", "visitor_limit=60",
            "max_checks=3", "upload_mb=80", "daily_live_limit=125", "daily_brief_limit=25",
            "gemini_key=no", "adaption_key=no", "kariaa_key=no",
        ):
            self.assertIn(part, line)
        self.assertNotIn("\n", line)

    def test_fixture_switches_and_a_missing_header_are_said(self):
        line = self.line({"SAMEDEAL_FAKE_READERS": "1"})
        self.assertIn("checks=fixture message_check=live job_market=fixture", line)
        self.assertIn("client_ip_header=not set", line)
        self.assertIn("message_check=fixture", self.line({"SAMEDEAL_FAKE_SCAM_CHECK": "1"}))

    def test_a_key_is_said_to_be_set_and_never_shown(self):
        line = self.line({}, key=lambda name: "invented-secret-value")
        self.assertIn("gemini_key=yes adaption_key=yes kariaa_key=yes", line)
        self.assertNotIn("invented-secret-value", line)


class ErrorLineTests(unittest.TestCase):
    def logged(self, readers, **options):
        output = io.StringIO()
        picture = image()
        with running(readers) as server, redirect_stderr(output):
            status = request(server, parts=[("promise_file", picture), ("contract_file", picture)], **options)[0]
        return status, output.getvalue()

    def failing(self, error):
        def fail(*args, **kwargs):
            raise error

        return CheckReaders(fail, fail)

    def test_a_failed_reader_leaves_its_class_and_no_text(self):
        for error, status, code in (
            (ValueError("INVENTED-DOCUMENT-TEXT"), 502, "reader_failed"),
            (TimeoutError("INVENTED-DOCUMENT-TEXT"), 504, "timeout"),
            (ReaderUnavailable("INVENTED-DOCUMENT-TEXT"), 503, "reader_not_connected"),
        ):
            with self.subTest(code):
                self.assertEqual(self.logged(self.failing(error)), (
                    status,
                    f"request failed: route=/api/checks status={status} code={code} "
                    f"exception={type(error).__name__}\n",
                ))

    def test_a_refused_origin_is_logged_without_the_origin(self):
        self.assertEqual(
            self.logged(self.failing(AssertionError()), origin="https://INVENTED-CALLER.example"),
            (403, "request failed: route=/api/checks status=403 code=origin_refused\n"),
        )

    def test_an_unknown_path_is_not_repeated(self):
        output = io.StringIO()
        with running(self.failing(AssertionError())) as server, redirect_stderr(output):
            connection = HTTPConnection(*server.server_address, timeout=5)
            connection.request("POST", "/INVENTED-PATH-TEXT", body=b"x")
            self.assertEqual(connection.getresponse().status, 404)
            connection.close()
        self.assertEqual(output.getvalue(), "request failed: route=other status=404 code=not_found\n")


class HealthAndOriginTests(unittest.TestCase):
    def test_head_answers_like_get_without_a_body(self):
        def ask(server, method, path):
            connection = HTTPConnection(*server.server_address, timeout=5)
            connection.request(method, path)
            response = connection.getresponse()
            result = response.status, response.getheader("Content-Length"), response.read()
            connection.close()
            return result

        def unused(*args, **kwargs):
            self.fail("A health check ran a reader")

        with running(CheckReaders(unused, unused)) as server:
            for path in ("/healthz", "/elsewhere"):
                with self.subTest(path):
                    status, length, body = ask(server, "GET", path)
                    self.assertEqual(ask(server, "HEAD", path), (status, length, b""))
                    self.assertEqual(int(length), len(body))

    def test_a_wildcard_origin_is_refused(self):
        for value in ("https://*.vercel.app", "https://samedeal.vercel.app,https://samedeal-*.vercel.app"):
            with self.subTest(value), self.assertRaises(ValueError):
                _allowed_origins(value)
        self.assertEqual(_allowed_origins("https://samedeal.vercel.app"), {"https://samedeal.vercel.app"})


class LibraryRefusalTests(unittest.TestCase):
    """What the standard library would answer by itself, with an HTML page naming Python."""

    def answer(self, data):
        """Send these bytes as they are; return status, headers and body."""
        def unused(*args, **kwargs):
            self.fail("A refused request ran a reader")

        output = io.StringIO()
        with running(CheckReaders(unused, unused)) as server, redirect_stderr(output):
            with socket.create_connection(server.server_address, timeout=10) as connection:
                connection.sendall(data)
                received = b""
                while chunk := connection.recv(65536):
                    received += chunk
        head, _, body = received.partition(b"\r\n\r\n")
        first, *rest = head.decode("iso-8859-1").split("\r\n")
        headers = dict(line.split(": ", 1) for line in rest)
        self.assertEqual(headers["Server"], "samedeal")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Vary"], "Origin")
        for leaked in (b"<", b"Python", b"BaseHTTP", b"INVENTED"):
            self.assertNotIn(leaked, received)
        self.assertNotIn("INVENTED", output.getvalue())
        return int(first.split()[1]), headers, json.loads(body)

    def test_a_method_we_do_not_serve_gets_our_code(self):
        for method in ("PUT", "DELETE", "PATCH", "TRACE", "INVENTED"):
            with self.subTest(method):
                status, headers, body = self.answer(
                    f"{method} /api/checks HTTP/1.1\r\nOrigin: {DEFAULT_ORIGIN}\r\n"
                    "Content-Length: 8\r\n\r\nINVENTED".encode(),
                )
                self.assertEqual((status, body), (404, {"error": "not_found"}))
                self.assertEqual(headers["Access-Control-Allow-Origin"], DEFAULT_ORIGIN)

    def test_another_site_is_not_allowed_to_read_it(self):
        status, headers, _ = self.answer(b"PUT /api/checks HTTP/1.1\r\nOrigin: https://INVENTED.example\r\n\r\n")
        self.assertEqual(status, 404)
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_a_request_line_that_is_not_http_gets_our_code(self):
        for line in (b"INVENTED\r\n", b"GET /INVENTED HTTP/INVENTED\r\n", b"GET / INVENTED HTTP/1.1\r\n",
                     b"POST /INVENTED\r\n", b"GET / HTTP/2.0\r\n"):
            with self.subTest(line=line):
                status, _, body = self.answer(line)
                self.assertEqual((status, body), (400, {"error": "invalid_request_length"}))

    def test_an_over_long_line_or_too_many_headers_get_our_code(self):
        start = b"GET /healthz HTTP/1.1\r\n"
        for label, status, data in (
            ("request line", 414, b"G" * 65537),
            ("header", 431, start + b"X-Invented: " + b"a" * (65537 - 12)),
            ("headers", 431, start + b"".join(b"X-%d: a\r\n" % number for number in range(101))),
        ):
            with self.subTest(label):
                got, _, body = self.answer(data)
                self.assertEqual((got, body), (status, {"error": "payload_too_large"}))


class StopTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Windows has no SIGTERM to send")
    def test_sigterm_stops_the_service_cleanly_after_it_says_how_it_started(self):
        environ = {name: value for name, value in os.environ.items() if not name.startswith("SAMEDEAL_")}
        environ.update(
            HOST="127.0.0.1", PORT="0", SAMEDEAL_FAKE_READERS="1", SAMEDEAL_FAKE_SCAM_CHECK="1",
            GEMINI_API_KEY="invented-secret-value",
        )
        with subprocess.Popen(
            [sys.executable, "-m", "api.check_server"], cwd=REPO, env=environ, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ) as process:
            stuck = Timer(60, process.kill)
            stuck.start()
            try:
                started = process.stdout.readline()
                process.send_signal(signal.SIGTERM)
                rest, errors = process.communicate(timeout=30)
            finally:
                stuck.cancel()
                process.kill()
        self.assertIn("checks=fixture", started)
        self.assertIn("gemini_key=yes", started)
        self.assertNotIn("invented-secret-value", started + rest + errors)
        self.assertEqual((process.returncode, errors), (0, ""))


if __name__ == "__main__":
    unittest.main()
