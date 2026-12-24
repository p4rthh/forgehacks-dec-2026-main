"""The deploy check against a service started here, rightly and wrongly set up (#92).

Fixture mode and stand-in servers only: no model call, nothing outside this machine.
"""

from __future__ import annotations

import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from threading import Thread
import unittest
from unittest import mock

from api import deploy_check
from api.check_server import CheckServer
from api.deploy_check import FAIL, NOT_CHECKED, PASS, DeployCheck
from api.limits import Limits, VisitorLimit
from api.reading_service import configured_readers

SITE = "http://localhost:3999"
# The service today names its Python version and answers PUT with the library's own page.
# Both are true findings, so the tests of a good setup leave them out.
KNOWN = {"PUT on an upload address gets our code", "no reply names a software version"}


@contextlib.contextmanager
def serving(server: ThreadingHTTPServer):
    thread = Thread(target=server.serve_forever, daemon=True)
    with contextlib.redirect_stderr(io.StringIO()):  # the service logs each refusal
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}"
        finally:
            server.shutdown()
            server.server_close()
            thread.join(5)


def service(*, origins: frozenset[str] = frozenset({SITE}), limits: Limits | None = None) -> CheckServer:
    if limits is None:
        limits = Limits(visitors=VisitorLimit(20))
    return CheckServer(("127.0.0.1", 0), configured_readers(fake=True), origins, limits=limits)


def checked(
    address: str, site: str | None = SITE, *, look_at_site: bool = False, **options: object,
) -> dict[str, tuple[str, str]]:
    """One run. SITE is only an origin here: no site listens there, so its pages are not fetched."""
    options.setdefault("visitor_limit", 20)
    options.setdefault("timeout", 20)
    skip = contextlib.nullcontext() if look_at_site else mock.patch.object(DeployCheck, "check_site", lambda self: None)
    with skip:
        lines = DeployCheck(address, site, **options).run()  # type: ignore[arg-type]
    return {line.name: (line.status, line.detail) for line in lines}


def failed(found: dict[str, tuple[str, str]]) -> set[str]:
    return {name for name, (status, _) in found.items() if status == FAIL}


class Stand(BaseHTTPRequestHandler):
    """A stand-in that answers what `pages` says, and nothing of ours otherwise."""

    pages: dict[tuple[str, str], tuple[int, dict[str, str], bytes]] = {}

    def log_message(self, format: str, *args: object) -> None:
        pass

    def answer(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        while length > 0:
            length -= len(self.rfile.read(min(length, 65536)) or b"x" * length)
        status, headers, body = self.pages.get(
            (self.command, self.path), self.pages.get((self.command, "*"), (404, {}, b"no such page")),
        )
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_PUT = do_OPTIONS = answer


def stand(pages: dict) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", 0), type("Pages", (Stand,), {"pages": pages}))


def html(body: str, **headers: str) -> tuple[int, dict[str, str], bytes]:
    return 200, {"Content-Type": "text/html; charset=utf-8", **headers}, body.encode()


def site_pages(script: str, *, policy: str | None = None) -> dict:
    page = html(
        '<script src="/app.js"></script>', **({"Content-Security-Policy": policy} if policy else {}),
    )
    return {
        ("GET", "/"): page, ("GET", "/check"): page, ("GET", "/message"): page,
        ("GET", "/app.js"): (200, {"Content-Type": "text/javascript"}, script.encode()),
    }


class GoodSetupTests(unittest.TestCase):
    def test_a_rightly_set_up_service_and_site(self):
        app = stand({})  # bound first: the service must know the site's address, and the site the service's
        app_address = f"http://127.0.0.1:{app.server_address[1]}"
        with serving(app), serving(service(origins=frozenset({app_address}))) as address:
            app.RequestHandlerClass.pages = site_pages(
                f'fetch("{address}/api/checks")', policy=f"default-src 'self'; connect-src 'self' {address}",
            )
            found = checked(address, app_address, look_at_site=True)
        self.assertEqual(failed(found), KNOWN, found)
        for name in ("the health address answers", "the site's origin is allowed",
                     "two files just under 10 MiB arrive", "a file over 10 MiB is refused by us",
                     "too many requests from one address are refused",
                     "a made-up address header does not get past it", "the site loads",
                     "the pages that call the service point at this address"):
            self.assertEqual(found[name][0], PASS, (name, found[name]))
        for name in ("the service uses https", "plain http does not serve the API",
                     "one real contract check on invented papers", "each visitor is counted separately"):
            self.assertEqual(found[name][0], NOT_CHECKED, (name, found[name]))

    def test_without_the_limit_probe_the_address_is_not_used_up(self):
        with serving(service()) as address:
            first = checked(address, limit_probe=False)
            second = checked(address, limit_probe=False)
        for found in (first, second):
            self.assertEqual(found["too many requests from one address are refused"][0], NOT_CHECKED)
            self.assertEqual(found["a broken PDF gets our code"][0], PASS)

    def test_a_second_run_in_ten_minutes_says_so_instead_of_failing(self):
        with serving(service()) as address:
            checked(address)
            again = checked(address)
        self.assertEqual(again["a broken PDF gets our code"][0], NOT_CHECKED)
        self.assertIn("wait 10 minutes", again["a broken PDF gets our code"][1])


class BadSetupTests(unittest.TestCase):
    """Every FAIL, seen once."""

    def test_the_site_is_not_among_the_allowed_origins(self):
        with serving(service(origins=frozenset({"http://localhost:1"}))) as address:
            found = checked(address)
        self.assertEqual(found["the site's origin is allowed"][0], FAIL)
        self.assertIn("SAMEDEAL_ALLOWED_ORIGINS", found["the site's origin is allowed"][1])
        # One wrong setting fails one line about the service, not every line after it.
        self.assertEqual(failed(found) - KNOWN, {"the site's origin is allowed"}, found)

    def test_no_visitor_limit(self):
        with serving(service(limits=Limits())) as address:
            found = checked(address)
        self.assertEqual(found["too many requests from one address are refused"][0], FAIL)
        self.assertEqual(found["a made-up address header does not get past it"][0], NOT_CHECKED)

    def test_a_trusted_header_with_no_proxy_in_front(self):
        limits = Limits(visitors=VisitorLimit(20), client_ip_header="X-Real-IP")
        with serving(service(limits=limits)) as address:
            found = checked(address)
        status, detail = found["a made-up address header does not get past it"]
        self.assertEqual(status, FAIL)
        self.assertTrue(detail.startswith("X-Real-IP gets past it"), detail)

    def test_fixture_readers_on_a_service_that_should_be_live(self):
        with serving(service()) as address:
            found = checked(address, one_check=True)
        status, detail = found["one real contract check on invented papers"]
        self.assertEqual(status, FAIL)
        self.assertIn("SAMEDEAL_FAKE_READERS", detail)

    def test_a_host_that_answers_with_pages_of_its_own(self):
        page = (502, {"Content-Type": "text/html", "Server": "nginx/1.25.3"},
                b'<h1>Bad gateway</h1> Traceback (most recent call last): File "/app/api/x.py"')
        health = (200, {"Content-Type": "application/json"}, json.dumps({"status": "ok"}).encode())
        echo = (204, {"Access-Control-Allow-Origin": "*"}, b"")
        host = stand({
            ("GET", "/healthz"): health, ("OPTIONS", "*"): echo, ("GET", "*"): page,
            ("POST", "*"): page, ("PUT", "*"): page,
        })
        with serving(host) as address:
            found = checked(address, local=False)
        for name in (
            "the service uses https", "plain http does not serve the API", "the site's origin is allowed",
            "another site's origin gets 403", "two files just under 10 MiB arrive",
            "a file over 10 MiB is refused by us", "a broken PDF gets our code",
            "an unknown form field gets our code", "an unknown JSON field gets our code",
            "GET on an upload address gets our code", "PUT on an upload address gets our code",
            "no refusal shows a file path or stack trace", "no reply names a software version",
            "too many requests from one address are refused",
        ):
            self.assertEqual(found[name][0], FAIL, (name, found[name]))

    def test_a_service_that_does_not_answer(self):
        closed = stand({})
        port = closed.server_address[1]
        closed.server_close()
        found = checked(f"http://127.0.0.1:{port}", timeout=5)
        self.assertEqual(found["the health address answers"][0], FAIL)
        self.assertEqual(found["everything else about the service"][0], NOT_CHECKED)

    def test_a_health_address_that_is_not_ours(self):
        with serving(stand({("GET", "/healthz"): html("hello")})) as address:
            found = checked(address)
        self.assertEqual(found["the health address answers"][0], FAIL)

    def test_a_site_built_for_another_service(self):
        other = "http://127.0.0.1:8799"
        app = stand(site_pages(f'fetch("{other}/api/checks")', policy=f"connect-src 'self' {other}"))
        with serving(service()) as address, serving(app) as site_address:
            found = checked(address, site_address, limit_probe=False, look_at_site=True)
        self.assertEqual(found["the pages that call the service point at this address"][0], FAIL)
        self.assertEqual(found["the site's security policy lets the browser call the service"][0], FAIL)

    def test_a_live_site_with_a_localhost_address_left_in_it(self):
        check = DeployCheck("https://service.invalid", "https://site.invalid")
        replies = {
            "/": html('<script src="/app.js"></script>'),
            "/app.js": (200, {}, b'"https://service.invalid" "http://127.0.0.1:8766"'),
        }

        def send(url: str, *args: object, **kwargs: object):
            status, headers, body = replies.get(url.removeprefix("https://site.invalid") or "/", replies["/"])
            return deploy_check.Reply(status, {name.lower(): value for name, value in headers.items()}, body, 0.0)

        with mock.patch.object(deploy_check, "send", send):
            check.check_site()
        found = {line.name: (line.status, line.detail) for line in check.lines}
        status, detail = found["the pages that call the service point at this address"]
        self.assertEqual(status, FAIL)
        self.assertIn("localhost", detail)
        self.assertEqual(found["the site uses https"][0], PASS)


class SecurityPolicyTests(unittest.TestCase):
    SERVICE = "https://api.example.com"
    PAGE = "https://site.example.com/check"

    def allows(self, *policies: str) -> bool:
        return deploy_check.browser_allows(list(policies), self.SERVICE, self.PAGE)

    def test_what_a_browser_would_let_through(self):
        for policy in (
            "", "frame-ancestors 'none'", "connect-src 'self' https://api.example.com",
            "Connect-Src https://API.example.com/", "default-src 'self'; connect-src https://api.example.com:443",
            "default-src https://api.example.com", "connect-src https://*.example.com", "connect-src https:",
            "connect-src *", "connect-src api.example.com",
            "connect-src https://api.example.com; connect-src 'none'",  # only the first one counts
        ):
            with self.subTest(policy=policy):
                self.assertTrue(self.allows(policy))

    def test_what_a_browser_would_block(self):
        for policies in (
            ("default-src 'self'",),
            ("CONNECT-SRC 'self'",),
            ("connect-src 'none'",),
            ("connect-src http://other.example.com",),
            ("connect-src https://api.example.com:8443",),
            ("connect-src https://example.com",),
            ("connect-src https://api.example.com/elsewhere",),
            ("frame-ancestors 'none', connect-src 'self'",),  # two headers, joined
            ("connect-src https://api.example.com", "default-src 'self'"),  # a header and a <meta>
        ):
            with self.subTest(policies=policies):
                self.assertFalse(self.allows(*policies))

    def test_the_site_line_fails_for_a_policy_on_any_page(self):
        with serving(service()) as address:
            pages = site_pages(f'fetch("{address}/api/checks")')
            pages[("GET", "/message")] = html('<script src="/app.js"></script>', **{
                "Content-Security-Policy": "default-src 'self'",
            })
            with serving(stand(pages)) as site_address:
                found = checked(address, site_address, limit_probe=False, look_at_site=True)
        status, detail = found["the site's security policy lets the browser call the service"]
        self.assertEqual(status, FAIL)
        self.assertTrue(detail.startswith("/message:"), detail)


class CommandTests(unittest.TestCase):
    def run_command(self, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = deploy_check.main(list(arguments))
        return code, out.getvalue()

    def test_exit_code_and_what_it_says_about_spending(self):
        with serving(service()) as address:
            code, text = self.run_command("--service", address, "--no-limit-probe")
        self.assertEqual(code, 1)  # the two known findings
        self.assertIn("No model call was made and nothing was spent.", text)
        self.assertIn("NOT CHECKED", text)
        for line in text.splitlines():
            if line.startswith(FAIL):
                self.assertTrue(any(name in line for name in KNOWN), line)

    def test_no_fail_exits_zero(self):
        with mock.patch.object(DeployCheck, "run", lambda self: [deploy_check.Line(PASS, "a", "b")]):
            code, text = self.run_command("--service", "https://service.invalid")
        self.assertEqual(code, 0)
        self.assertIn("1 PASS, 0 FAIL", text)

    def test_an_address_that_is_not_one_is_refused(self):
        for address in ("service.invalid", "ftp://service.invalid", "https://name@service.invalid"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
                deploy_check.main(["--service", address])
            self.assertEqual(stopped.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
