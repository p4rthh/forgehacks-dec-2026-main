"""Check a service that is already deployed, from outside (#92).

    python -m api.deploy_check --service https://... --site https://...

It only gets addresses. By default no request it sends can reach a reading model, so nothing
is spent: every upload is one the service refuses before reading. ``--one-check`` adds one
real contract check on invented papers. It prints codes and counts, never a key, a reply's
words or a document's.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from html.parser import HTMLParser
import http.client
from ipaddress import ip_address
import json
from pathlib import Path
import re
import sys
from time import monotonic
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

from api.check_server import MAX_FILE_BYTES, ROUTES
from api.limits import DEFAULT_VISITOR_REQUESTS

PASS, FAIL, NOT_CHECKED = "PASS", "FAIL", "NOT CHECKED"
TESTSET = Path(__file__).resolve().parent.parent / "testset"

FOREIGN_ORIGIN = "https://not-samedeal.invalid"
# Headers a proxy may write the visitor's address in. A visitor can type any of them too.
ADDRESS_HEADERS = (
    "X-Real-IP", "X-Forwarded-For", "CF-Connecting-IP", "True-Client-IP", "X-Client-IP",
    "Fly-Client-IP", "Forwarded",
)
# Under the limit by enough for the form around it, and one byte over it.
NEAR_LIMIT = MAX_FILE_BYTES - 1024
OVER_LIMIT = MAX_FILE_BYTES + 1
SITE_PAGES = ("/", "/check", "/message")
CALLING_PAGES = ("/check", "/message")
MAX_REPLY_BYTES = 8 * 1024 * 1024
MAX_SCRIPTS = 80
ONE_CHECK_SECONDS = 160

_PATH_OR_TRACE = re.compile(r'Traceback \(most recent|File "|[\\/](?:app|usr|home|site-packages)[\\/]|\b\w+\.py\b')
_VERSION = re.compile(r"\b(?:Python|BaseHTTP|SimpleHTTP|nginx|Apache|gunicorn|uvicorn|Werkzeug)/\d", re.I)


@dataclass(frozen=True)
class Line:
    status: str
    name: str
    detail: str


@dataclass(frozen=True)
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes
    seconds: float

    @property
    def json(self) -> object:
        try:
            return json.loads(self.body)
        except (ValueError, RecursionError):
            return None

    @property
    def code(self) -> str | None:
        """Our error code, when the reply carries one."""
        data = self.json
        code = data.get("error") if isinstance(data, dict) else None
        return code if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,40}", code) else None

    @property
    def said(self) -> str:
        """What came back, without repeating anything the reply says."""
        return f"{self.status} {self.code}" if self.code else f"{self.status} with no error code of ours"


class Unreachable(Exception):
    """No HTTP answer. Holds the kind of failure only."""


def send(
    url: str, method: str = "GET", *, headers: dict[str, str] | None = None, body: bytes = b"", timeout: float = 20,
) -> Reply:
    parts = urlsplit(url)
    connection_class = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    started = monotonic()
    connection = connection_class(parts.hostname or "", parts.port, timeout=timeout)
    try:
        try:
            connection.request(
                method, (parts.path or "/") + (f"?{parts.query}" if parts.query else ""), body=body or None,
                headers={"User-Agent": "samedeal-deploy-check", **(headers or {})},
            )
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            if connection.sock is None:
                raise
            # Refused before the whole body was taken: the answer may still be there.
        response = connection.getresponse()
        data = response.read(MAX_REPLY_BYTES)
        found: dict[str, str] = {}
        for name, value in response.getheaders():
            name = name.lower()
            found[name] = f"{found[name]}, {value}" if name in found else value
        return Reply(response.status, found, data, monotonic() - started)
    except (OSError, http.client.HTTPException) as error:
        raise Unreachable(type(error).__name__) from None
    finally:
        connection.close()


def is_local(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


def form(fields: list[tuple[str, bytes]]) -> tuple[str, bytes]:
    boundary = "samedeal-" + uuid4().hex
    body: list[bytes] = []
    for name, contents in fields:
        head = f'Content-Disposition: form-data; name="{name}"'
        if name.endswith("_file"):
            head += '; filename="invented.bin"'
        body.extend([f"--{boundary}\r\n{head}\r\n\r\n".encode(), contents, b"\r\n"])
    body.append(f"--{boundary}--\r\n".encode())
    return f"multipart/form-data; boundary={boundary}", b"".join(body)


def _place(address: str) -> tuple[str, str, int | None]:
    parts = urlsplit(address)
    scheme = parts.scheme.lower()
    return scheme, (parts.hostname or "").lower(), parts.port or {"http": 80, "https": 443}.get(scheme)


def _source_allows(source: str, service: str, page: str) -> bool:
    """One entry of a security policy's source list."""
    source = source.lower()
    scheme, host, port = _place(service)
    if source == "'self'":
        return _place(page) == (scheme, host, port)
    if source == "*":
        return scheme in ("http", "https")
    if source.endswith(":") and "/" not in source:
        return source[:-1] == scheme
    try:
        parts = urlsplit(source if "://" in source else f"//{source}")
        wanted, named = parts.port, parts.hostname or ""
    except ValueError:
        return False
    if parts.path not in ("", "/"):
        return False  # a path narrows it; the site is not built with one, so it is worth a look
    if parts.scheme and parts.scheme != scheme and (parts.scheme, scheme) != ("http", "https"):
        return False
    if port != (wanted or {"http": 80, "https": 443}.get(scheme)):
        return False
    return host.endswith(named[1:]) if named.startswith("*.") else host == named


def browser_allows(policies: list[str], service: str, page: str) -> bool:
    """Whether a page sent with these security policies may connect to the service.

    Every policy applies, each one falls back from connect-src to default-src, and a repeated
    directive counts only once, as browsers do it.
    """
    for header in policies:
        for policy in header.split(","):  # send() joins repeated headers with a comma
            directives: dict[str, list[str]] = {}
            for part in policy.split(";"):
                if words := part.split():
                    directives.setdefault(words[0].lower(), words[1:])
            sources = directives.get("connect-src", directives.get("default-src"))
            if sources is not None and not any(_source_allows(source, service, page) for source in sources):
                return False
    return True


class _Scripts(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []
        self.policies: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "meta" and (values.get("http-equiv") or "").lower() == "content-security-policy":
            self.policies.append(values.get("content") or "")
        elif tag == "script" and values.get("src"):
            self.found.append(values["src"] or "")
        elif tag == "link" and "script" in (values.get("as") or "") and values.get("href"):
            self.found.append(values["href"] or "")


class DeployCheck:
    def __init__(
        self, service: str, site: str | None = None, *, one_check: bool = False, limit_probe: bool = True,
        visitor_limit: int = DEFAULT_VISITOR_REQUESTS, timeout: float = 30,
        local: bool | None = None,
    ) -> None:
        self.service = service.rstrip("/")
        self.site = site.rstrip("/") if site else None
        self.origin = origin_of(self.site) if self.site else None
        self.one_check = one_check
        self.limit_probe = limit_probe
        self.visitor_limit = visitor_limit
        self.timeout = timeout
        # A service on this machine has no https to check.
        self.local = is_local(self.service) if local is None else local
        # Sent with a request only once the service has said it allows it, so that a wrong list of
        # origins fails one line and not every line after it.
        self.sent_origin: str | None = None
        self.lines: list[Line] = []
        self.refusals: list[Reply] = []  # every reply to a bad request, looked over for what it gives away

    def add(self, status: str, name: str, detail: str) -> None:
        self.lines.append(Line(status, name, detail))

    def ask(self, path: str, method: str = "GET", **kwargs: object) -> Reply:
        kwargs.setdefault("timeout", self.timeout)
        return send(self.service + path, method, **kwargs)  # type: ignore[arg-type]

    def post(
        self, path: str, content_type: str, body: bytes, *, extra: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> Reply:
        headers = {"Content-Type": content_type, **self.origin_header(), **(extra or {})}
        return self.ask(path, "POST", headers=headers, body=body, timeout=timeout or self.timeout)

    def origin_header(self) -> dict[str, str]:
        return {"Origin": self.sent_origin} if self.sent_origin else {}

    def expect(self, name: str, send_it, status: int | None, code: str | None, good: str) -> None:
        """One request that must be refused with our own code. status None accepts any 4xx."""
        try:
            reply = send_it()
        except Unreachable as error:
            self.add(FAIL, name, f"no answer ({error})")
            return
        self.refusals.append(reply)
        right_status = reply.status == status if status is not None else 400 <= reply.status < 500
        if reply.code == "rate_limited" and code != "rate_limited":
            self.add(NOT_CHECKED, name, "this address has used up its allowance; wait 10 minutes and run again")
        elif not right_status or reply.code is None or (code is not None and reply.code != code):
            self.add(FAIL, name, f"expected {status or '4xx'} {code or 'with a code of ours'}, got {reply.said}")
        elif self.sent_origin and reply.headers.get("access-control-allow-origin") != self.sent_origin:
            self.add(FAIL, name, f"{reply.said}, but the site may not read it: no allowed-origin header")
        else:
            self.add(PASS, name, good.format(seconds=reply.seconds, said=reply.said))

    # 1. The address

    def check_address(self) -> None:
        secure, plain = "the service uses https", "plain http does not serve the API"
        if self.local:
            self.add(NOT_CHECKED, secure, "a local address")
            self.add(NOT_CHECKED, plain, "a local address")
            return
        parts = urlsplit(self.service)
        if parts.scheme != "https":
            self.add(FAIL, secure, "the address given starts with http")
        else:
            self.add(PASS, secure, "certificate accepted if the health line passes")
        base = f"http://{parts.netloc}{parts.path}"
        served = []
        answers = []
        for method, path in (("GET", "/healthz"), ("POST", "/api/checks")):
            try:
                reply = send(base + path, method, timeout=self.timeout)
            except Unreachable as error:
                answers.append(f"{method} no answer ({error})")
                continue
            ours = reply.json == {"status": "ok"} if method == "GET" else reply.code is not None
            answers.append(f"{method} {reply.status}")
            if ours:
                served.append(f"{method} {path}")
        if served:
            self.add(FAIL, plain, "served over http: " + ", ".join(served))
        else:
            self.add(PASS, plain, "; ".join(answers))

    def check_health(self) -> bool:
        name = "the health address answers"
        try:
            reply = self.ask("/healthz", timeout=max(self.timeout, 90))
        except Unreachable as error:
            self.add(FAIL, name, f"no answer ({error})")
            return False
        if reply.status != 200 or reply.json != {"status": "ok"}:
            self.add(FAIL, name, f"got {reply.said}, not 200 with status ok")
            return False
        self.add(PASS, name, f"first answer after {reply.seconds:.2f} s")
        return True

    # 2. Who may call it from a browser

    def check_origins(self) -> None:
        allowed, foreign = "the site's origin is allowed", "another site's origin gets 403"
        if self.origin is None:
            self.add(NOT_CHECKED, allowed, "no --site given")
        else:
            wrong = []
            for route in ROUTES:
                try:
                    reply = self.ask(route, "OPTIONS", headers={
                        "Origin": self.origin, "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": "content-type",
                    })
                except Unreachable as error:
                    wrong.append(f"{route} no answer ({error})")
                    continue
                if reply.status != 204 or reply.headers.get("access-control-allow-origin") != self.origin:
                    wrong.append(f"{route} {reply.said}")
            if wrong:
                self.add(FAIL, allowed, f"{'; '.join(wrong)}. Is {self.origin} in SAMEDEAL_ALLOWED_ORIGINS?")
            else:
                self.sent_origin = self.origin
                self.add(PASS, allowed, f"{self.origin} on {len(ROUTES)} routes")

        wrong = []
        for route in ROUTES:
            try:
                reply = self.ask(route, "OPTIONS", headers={
                    "Origin": FOREIGN_ORIGIN, "Access-Control-Request-Method": "POST",
                })
            except Unreachable as error:
                wrong.append(f"{route} no answer ({error})")
                continue
            self.refusals.append(reply)
            if reply.status != 403 or reply.headers.get("access-control-allow-origin") in (FOREIGN_ORIGIN, "*"):
                wrong.append(f"{route} {reply.said}")
        if wrong:
            self.add(FAIL, foreign, "; ".join(wrong))
        else:
            self.add(PASS, foreign, f"refused on {len(ROUTES)} routes")

    # 3 and 4. Uploads and bad input. None of these reaches a reader.

    def check_uploads(self) -> None:
        near = bytes(NEAR_LIMIT)
        kind, body = form([("promise_file", near), ("contract_file", near)])
        self.expect(
            "two files just under 10 MiB arrive",
            lambda: self.post("/api/checks", kind, body, timeout=max(self.timeout, 180)),
            415, "unsupported_file_type", "both arrived and were looked at, in {seconds:.1f} s",
        )
        kind_over, body_over = form([("promise_text", b"Invented offer"), ("contract_file", bytes(OVER_LIMIT))])
        self.expect(
            "a file over 10 MiB is refused by us",
            lambda: self.post("/api/checks", kind_over, body_over, timeout=max(self.timeout, 180)),
            413, "file_too_large", "{said}",
        )

    def check_bad_input(self) -> None:
        def upload(fields: list[tuple[str, bytes]]):
            kind, body = form(fields)
            return lambda: self.post("/api/checks", kind, body)

        offer = ("promise_text", b"Invented offer")
        self.expect(
            "a broken PDF gets our code",
            upload([offer, ("contract_file", b"%PDF-1.7\nnot a real file\n%%EOF\n")]), 422, "invalid_pdf", "{said}",
        )
        self.expect(
            "an unknown form field gets our code",
            upload([offer, ("contract_file", b"x"), ("extra", b"x")]), 400, "invalid_multipart", "{said}",
        )
        self.expect(
            "an unknown JSON field gets our code",
            lambda: self.post("/api/job-market", "application/json", b'{"unknown_field": 1}'),
            400, "unexpected_field", "{said}",
        )
        headers = self.origin_header()
        self.expect(
            "GET on an upload address gets our code",
            lambda: self.ask("/api/checks", headers=headers), 404, "not_found", "{said}",
        )
        self.expect(
            "PUT on an upload address gets our code",
            lambda: self.ask("/api/checks", "PUT", headers=headers), None, None, "{said}",
        )

    def check_replies(self) -> None:
        """What the refusals above gave away."""
        paths = "no refusal shows a file path or stack trace"
        versions = "no reply names a software version"
        if not self.refusals:
            self.add(NOT_CHECKED, paths, "nothing answered")
            self.add(NOT_CHECKED, versions, "nothing answered")
            return
        texts = [reply.body.decode("utf-8", "replace") for reply in self.refusals]
        if any(_PATH_OR_TRACE.search(text) for text in texts):
            self.add(FAIL, paths, "a reply holds one")
        else:
            self.add(PASS, paths, f"{len(texts)} refusals looked at")
        named = set()
        for reply, text in zip(self.refusals, texts):
            for where, value in (("Server header", reply.headers.get("server", "")),
                                 ("X-Powered-By header", reply.headers.get("x-powered-by", "")), ("reply", text)):
                if _VERSION.search(value):
                    named.add(where)
        if named:
            self.add(FAIL, versions, "named in: " + ", ".join(sorted(named)))
        else:
            self.add(PASS, versions, "none in the replies or their headers")

    # --one-check

    def check_one(self) -> None:
        name = "one real contract check on invented papers"
        if not self.one_check:
            self.add(NOT_CHECKED, name, "not asked for (--one-check): the model keys are not tried")
            return
        offer = (TESTSET / "promises" / "promise_001" / "promise.txt").read_bytes()
        contract = (TESTSET / "cases" / "case_001" / "contract.pdf").read_bytes()
        kind, body = form([("promise_text", offer), ("contract_file", contract)])
        try:
            reply = self.post("/api/checks", kind, body, timeout=ONE_CHECK_SECONDS)
        except Unreachable as error:
            self.add(FAIL, name, f"no answer ({error})")
            return
        data = reply.json
        if reply.status != 200 or not isinstance(data, dict) or not isinstance(data.get("facts"), list):
            self.add(FAIL, name, f"got {reply.said} after {reply.seconds:.0f} s")
        elif data.get("invented") is not False:
            self.add(FAIL, name, "the service answers with invented fixture results: SAMEDEAL_FAKE_READERS is on")
        else:
            self.add(PASS, name, f"{len(data['facts'])} terms compared in {reply.seconds:.0f} s")

    # 5. The per-visitor limit. Last on the service, because it uses up this address's allowance.

    def check_visitor_limit(self) -> None:
        limit, dodge = "too many requests from one address are refused", "a made-up address header does not get past it"
        separate = "each visitor is counted separately"
        unseen = (
            "cannot be seen from one machine, where the proxy's address and yours look alike. Within 10 minutes, "
            "try a check from another network (a phone on mobile data): if that is refused too, everyone shares "
            "one limit, and SAMEDEAL_CLIENT_IP_HEADER is wrong or not set"
        )
        if not self.limit_probe:
            self.add(NOT_CHECKED, limit, "skipped (--no-limit-probe)")
            self.add(NOT_CHECKED, dodge, "skipped (--no-limit-probe)")
            self.add(NOT_CHECKED, separate, unseen)
            return
        kind, body = form([("promise_text", b"Invented offer")])  # refused for the missing contract

        def one(extra: dict[str, str] | None = None) -> Reply:
            return self.post("/api/checks", kind, body, extra=extra)

        most = self.visitor_limit + 5
        sent = 0
        try:
            while sent < most:
                sent += 1
                if one().code == "rate_limited":
                    break
            else:
                self.add(FAIL, limit, f"none of {most} requests was refused; the limit should be {self.visitor_limit}")
                self.add(NOT_CHECKED, dodge, "the limit was never reached")
                self.add(NOT_CHECKED, separate, unseen)
                return
            self.add(PASS, limit, f"refused at request {sent} of this step")
            passed = []
            for number, header in enumerate(ADDRESS_HEADERS, start=1):
                address = f"203.0.113.{number}"  # reserved for examples: nobody's address
                value = f"for={address}" if header == "Forwarded" else address
                if one({header: value}).code != "rate_limited":
                    passed.append(header)
        except Unreachable as error:
            self.add(FAIL, limit, f"no answer at request {sent} ({error})")
            self.add(NOT_CHECKED, separate, unseen)
            return
        if passed:
            self.add(
                FAIL, dodge,
                f"{', '.join(passed)} gets past it: the service trusts a header that the visitor can write",
            )
        else:
            self.add(PASS, dodge, f"{len(ADDRESS_HEADERS)} headers tried")
        self.add(NOT_CHECKED, separate, unseen)

    # 6. The site

    def fetch_page(self, url: str) -> tuple[str, Reply]:
        for _ in range(4):
            reply = send(url, timeout=self.timeout)
            if reply.status not in (301, 302, 307, 308):
                return url, reply
            url = urljoin(url, reply.headers.get("location", ""))
        return url, reply

    def check_site(self) -> None:
        loads, points = "the site loads", "the pages that call the service point at this address"
        secure, policy = "the site uses https", "the site's security policy lets the browser call the service"
        if self.site is None:
            for name in (loads, secure, points, policy):
                self.add(NOT_CHECKED, name, "no --site given")
            return
        if is_local(self.site):
            self.add(NOT_CHECKED, secure, "a local address")
        else:
            self.add(PASS if urlsplit(self.site).scheme == "https" else FAIL, secure, f"given as {self.origin}")

        scripts: dict[str, str] = {}
        pages: dict[str, list[str]] = {}
        broken = []
        policies: dict[str, list[str]] = {}  # per page: the header and any <meta> policy
        for page in SITE_PAGES:
            try:
                url, reply = self.fetch_page(self.site + page)
                if reply.status != 200 or "text/html" not in reply.headers.get("content-type", ""):
                    broken.append(f"{page} {reply.status}")
                    continue
                parser = _Scripts()
                parser.feed(reply.body.decode("utf-8", "replace"))
                policies[page] = [reply.headers.get("content-security-policy", ""), *parser.policies]
                pages[page] = []
                for source in parser.found:
                    address = urljoin(url, source)
                    if origin_of(address) != origin_of(url):
                        continue
                    if address not in scripts and len(scripts) < MAX_SCRIPTS:
                        scripts[address] = send(address, timeout=self.timeout).body.decode("utf-8", "replace")
                    pages[page].append(scripts.get(address, ""))
            except Unreachable as error:
                broken.append(f"{page} no answer ({error})")
        if broken:
            self.add(FAIL, loads, "; ".join(broken))
        else:
            self.add(PASS, loads, f"{', '.join(SITE_PAGES)} answer 200")

        missing = [
            page for page in CALLING_PAGES
            if page not in pages or not any(self.service in text for text in pages[page])
        ]
        left_over = not is_local(self.service) and any(
            re.search(r"https?://(?:127\.0\.0\.1|localhost):87\d\d", text) for text in scripts.values()
        )
        if missing:
            self.add(
                FAIL, points,
                f"no script of {', '.join(missing)} names {self.service}: build the site with "
                "NEXT_PUBLIC_SAMEDEAL_API_URL set to it",
            )
        elif left_over:
            self.add(FAIL, points, "a script still names a service on localhost")
        else:
            self.add(PASS, points, f"{', '.join(CALLING_PAGES)} name it")

        # Every page: moving on from the front page keeps the policy the front page was sent with.
        blocked = [
            page for page, rules in policies.items()
            if not browser_allows(rules, self.service, self.site + page)
        ]
        if blocked:
            self.add(
                FAIL, policy,
                f"{', '.join(blocked)}: the security policy does not allow {origin_of(self.service)}, "
                "so the browser blocks uploads",
            )
        elif not policies:
            self.add(NOT_CHECKED, policy, "no page loaded")
        else:
            self.add(PASS, policy, f"allowed on {', '.join(policies)}")

    def run(self) -> list[Line]:
        self.check_address()
        if self.check_health():
            self.check_origins()
            self.check_uploads()
            self.check_bad_input()
            self.check_one()
            self.check_replies()
            self.check_visitor_limit()
        else:
            self.add(NOT_CHECKED, "everything else about the service", "it did not answer the health check")
        self.check_site()
        self.add(NOT_CHECKED, "sign-in, saved cases and sharing", "they go to Momen, not to this service")
        self.add(NOT_CHECKED, "the daily limits and the time limits", "trying them would spend checks or hours")
        return self.lines


def report(lines: list[Line], *, one_check: bool, limit_probe: bool) -> str:
    counts = {status: sum(line.status == status for line in lines) for status in (PASS, FAIL, NOT_CHECKED)}
    text = [f"{line.status:<12}{line.name}: {line.detail}" for line in lines]
    text.append("")
    text.append(f"{counts[PASS]} PASS, {counts[FAIL]} FAIL, {counts[NOT_CHECKED]} NOT CHECKED")
    text.append(
        "One real contract check was asked for: it may have spent model credits."
        if one_check else "No model call was made and nothing was spent."
    )
    if limit_probe:
        text.append("This address may now be refused for up to 10 minutes (rate_limited).")
    return "\n".join(text)


def _address(text: str) -> str:
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query or parts.fragment:
        raise argparse.ArgumentTypeError("give an http or https address, with no user name, query or #")
    parts.port  # raises for a port that is not a number
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m api.deploy_check", description=__doc__.splitlines()[0])
    parser.add_argument("--service", required=True, type=_address, help="the check service's address")
    parser.add_argument("--site", type=_address, help="the web app's address")
    parser.add_argument("--one-check", action="store_true", help="also run one real contract check (spends credits)")
    parser.add_argument(
        "--no-limit-probe", action="store_true",
        help="do not try the per-visitor limit, which leaves this address refused for up to 10 minutes",
    )
    parser.add_argument(
        "--visitor-limit", type=int, default=DEFAULT_VISITOR_REQUESTS,
        help="SAMEDEAL_VISITOR_LIMIT as the service was set (default %(default)s)",
    )
    parser.add_argument("--timeout", type=float, default=30, help="seconds to wait for one answer")
    args = parser.parse_args(argv)
    check = DeployCheck(
        args.service, args.site, one_check=args.one_check, limit_probe=not args.no_limit_probe,
        visitor_limit=args.visitor_limit, timeout=args.timeout,
    )
    lines = check.run()
    sys.stdout.write(report(lines, one_check=args.one_check, limit_probe=not args.no_limit_probe) + "\n")
    return 1 if any(line.status == FAIL for line in lines) else 0


if __name__ == "__main__":
    raise SystemExit(main())
