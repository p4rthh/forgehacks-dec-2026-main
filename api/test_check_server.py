"""Offline HTTP, upload lifecycle, and case-privacy regressions."""

from contextlib import contextmanager, redirect_stderr
from http.client import HTTPConnection
from http.server import HTTPServer
import io
import json
from pathlib import Path
import tempfile
from threading import Event, Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from unittest.mock import patch

import pymupdf
from PIL import Image, ImageDraw, ImageFilter

from api.cases import SQLiteCaseStore
from api.check_server import (
    CheckServer, MAX_BODY_BYTES, MAX_FILE_BYTES, MAX_PDF_PAGES, DEFAULT_ORIGIN, _allowed_origins,
)
from api.checks import create_case
from api.readings_cache import ReadingsCache, demo_inputs
from api.reading_service import (
    REPO,
    TESTSET,
    CheckReaders,
    ReaderUnavailable,
    _READER_CACHE_FILES,
    _live_model_key,
    configured_readers,
)

BOUNDARY = "SameDealTestBoundary"
MULTIPART = f"multipart/form-data; boundary={BOUNDARY}"


def image(kind: str = "PNG", size: tuple[int, int] = (900, 650)) -> bytes:
    with io.BytesIO() as stream:
        Image.new("RGB", size, "white").save(stream, format=kind)
        return stream.getvalue()


def pdf(pages: int) -> bytes:
    with pymupdf.open() as document:
        for _ in range(pages):
            document.new_page()
        return document.tobytes()


def multipart(parts: list[tuple[str, bytes]]) -> bytes:
    body = bytearray()
    for name, value in parts:
        disposition = f'Content-Disposition: form-data; name="{name}"'
        if name.endswith("_file"):
            disposition += '; filename="PRIVATE-INPUT.txt"'
        body.extend(f"--{BOUNDARY}\r\n{disposition}\r\n\r\n".encode())
        body.extend(value)
        body.extend(b"\r\n")
    body.extend(f"--{BOUNDARY}--\r\n".encode())
    return bytes(body)


@contextmanager
def running(readers: CheckReaders, **options):
    with CheckServer(("127.0.0.1", 0), readers, frozenset({DEFAULT_ORIGIN}), **options) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def request(server: HTTPServer, *, parts=None, origin=DEFAULT_ORIGIN, method="POST",
            headers=None, content_type=MULTIPART):
    outgoing = {"Content-Type": content_type, **(headers or {})}
    if origin is not None:
        outgoing["Origin"] = origin
    data = None if parts is None else multipart(parts)
    req = Request(f"http://127.0.0.1:{server.server_port}/api/checks", data=data,
                  headers=outgoing, method=method)
    try:
        response = urlopen(req, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        return response.status, json.loads(raw) if raw else None, response.headers


class CheckServerTests(unittest.TestCase):
    def setUp(self):
        self.fixture = configured_readers(fake=True)
        self.png = image()
        self.valid = [("promise_text", b"PRIVATE-PASTE"), ("contract_file", self.png)]

    def test_invented_fixtures_complete_http_check(self):
        with running(self.fixture) as server:
            status, payload, headers = request(server, parts=self.valid)
            self.assertEqual(status, 200)
            self.assertTrue(payload["invented"])
            self.assertEqual(set(payload), {"id", "invented", "documents", "facts", "warnings", "rule_flags"})
            self.assertEqual(len(payload["facts"]), 11)
            self.assertGreater(len(payload["warnings"]), 0)
            self.assertIsInstance(payload["rule_flags"], list)
            self.assertGreater(len(payload["rule_flags"]), 0)
            self.assertNotIn("PRIVATE-PASTE", json.dumps(payload))
            self.assertEqual(headers["Access-Control-Allow-Origin"], DEFAULT_ORIGIN)
            self.assertEqual(headers["Cache-Control"], "no-store")

    def test_file_content_overrides_the_original_name_and_controls_temp_suffix(self):
        paths: list[Path] = []

        def read_promise(text=None, path=None):
            self.assertIsNone(text)
            self.assertEqual(path.suffix, ".jpg")
            self.assertTrue(path.is_file())
            paths.append(path)
            return self.fixture.promise(path=path)

        def read_contract(path):
            self.assertFalse(paths[0].exists())
            self.assertEqual(path.suffix, ".pdf")
            self.assertTrue(path.is_file())
            paths.append(path)
            return self.fixture.contract(path)

        live = CheckReaders(read_promise, read_contract)
        with running(live) as server:
            status, payload, _ = request(server, parts=[
                ("promise_file", image("JPEG")), ("contract_file", pdf(4)),
            ])
        self.assertEqual(status, 200)
        self.assertFalse(payload["invented"])
        self.assertEqual(len(paths), 2)
        self.assertTrue(all(not path.exists() for path in paths))

    def test_files_are_deleted_and_reader_errors_never_echo_or_log_data(self):
        paths: list[Path] = []

        def fail_contract(path):
            self.assertTrue(path.exists())
            paths.append(path)
            raise RuntimeError("PRIVATE-KEY and PRIVATE-PASSPORT-NUMBER")

        readers = CheckReaders(self.fixture.promise, fail_contract)
        capture = io.StringIO()
        with redirect_stderr(capture), running(readers) as server:
            status, body, _ = request(server, parts=[
                ("promise_file", self.png), ("contract_file", self.png),
            ])
        self.assertEqual((status, body), (502, {"error": "reader_failed"}))
        self.assertEqual(len(paths), 1)
        self.assertFalse(paths[0].exists())
        # The one line a failure leaves names its kind only, never what it said.
        self.assertEqual(
            capture.getvalue(),
            "request failed: route=/api/checks status=502 code=reader_failed exception=RuntimeError\n",
        )

    def test_upload_validation_fails_before_invoke_readers(self):
        def unexpected(*args, **kwargs):
            self.fail("A reader ran after the upload was refused")

        cases = [
            (self.valid[:1], 400, "missing_contract_file"),
            (self.valid[1:], 400, "exactly_one_promise_required"),
            (self.valid + [("promise_file", self.png)], 400, "exactly_one_promise_required"),
            (self.valid + [("contract_file", self.png)], 400, "invalid_multipart"),
            (self.valid + [("unknown", b"foo")], 400, "invalid_multipart"),
            ([("promise_text", b" "), self.valid[1]], 400, "empty_promise_text"),
            ([("promise_text", b"\xff"), self.valid[1]], 400, "invalid_promise_text"),
            ([self.valid[0], ("contract_file", b"")], 400, "empty_file"),
            ([self.valid[0], ("contract_file", b"plain text")], 415, "unsupported_file_type"),
            ([self.valid[0], ("contract_file", b"\x89PNG\r\n\x1a\n")], 422, "invalid_image"),
            ([self.valid[0], ("contract_file", b"%PDF-bad")], 422, "invalid_pdf"),
            # A note that only mentions the mark is no damaged PDF; a damaged one with stray words still is.
            ([self.valid[0], ("contract_file", b"A PDF begins with %PDF- and these bytes do not.")], 415,
             "unsupported_file_type"),
            ([self.valid[0], ("contract_file", b"scanner note\n%PDF-1.7\n1 0 obj broken")], 422, "invalid_pdf"),
            ([self.valid[0], ("contract_file", pdf(MAX_PDF_PAGES + 1))], 422, "too_many_pages"),
            ([self.valid[0], ("contract_file", b"x" * (MAX_FILE_BYTES + 1))], 413, "file_too_large"),
        ]
        with running(CheckReaders(unexpected, unexpected)) as server:
            for parts, expected_status, expected_code in cases:
                with self.subTest(error=expected_code):
                    status, body, _ = request(server, parts=parts)
                    self.assertEqual((status, body), (expected_status, {"error": expected_code}))
            status, body, _ = request(server, parts=self.valid, content_type="application/json")
            self.assertEqual((status, body), (415, {"error": "unsupported_media_type"}))

    def test_body_limit_is_enforced_without_reading_payload(self):
        with running(self.fixture) as server:
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            try:
                connection.putrequest("POST", "/api/checks")
                connection.putheader("Origin", DEFAULT_ORIGIN)
                connection.putheader("Content-Length", str(MAX_BODY_BYTES + 1))
                connection.endheaders()
                response = connection.getresponse()
                self.assertEqual((response.status, json.load(response)),
                                 (413, {"error": "payload_too_large"}))
            finally:
                connection.close()

    def test_cors_is_an_exact_allowlist(self):
        with running(self.fixture) as server:
            status, body, headers = request(server, method="OPTIONS", headers={
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            })
            self.assertEqual((status, body), (204, None))
            self.assertEqual(headers["Access-Control-Allow-Origin"], DEFAULT_ORIGIN)
            self.assertIn("POST", headers["Access-Control-Allow-Methods"])
            for origin in ("null", "http://localhost:3000.example.invalid", "http://localhost:3001"):
                with self.subTest(origin=origin):
                    status, body, headers = request(server, parts=self.valid, origin=origin)
                    self.assertEqual((status, body), (403, {"error": "origin_refused"}))
                    self.assertIsNone(headers.get("Access-Control-Allow-Origin"))
            status, body, _ = request(server, method="OPTIONS", headers={
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "X-Unknown",
            })
            self.assertEqual((status, body), (403, {"error": "cors_preflight_refused"}))
            self.assertEqual(request(server, parts=self.valid, origin=None)[0], 200)
        with self.assertRaises(ValueError):
            _allowed_origins("*")

    def test_rejected_post_delivers_its_response_without_parsing_the_body(self):
        def unexpected(*args, **kwargs):
            self.fail("An origin-refused body reached a reader")

        with running(CheckReaders(unexpected, unexpected)) as server:
            for _ in range(8):
                status, body, headers = request(server, parts=self.valid, origin="http://localhost:3001")
                self.assertEqual((status, body), (403, {"error": "origin_refused"}))
                self.assertIsNone(headers.get("Access-Control-Allow-Origin"))

    def test_unconfigured_reader_has_a_safe_error(self):
        def offline(text=None, path=None):
            raise ReaderUnavailable("PRIVATE-CONFIG-VALUE")

        with running(CheckReaders(offline, self.fixture.contract)) as server:
            status, body, _ = request(server, parts=self.valid)
        self.assertEqual((status, body), (503, {"error": "reader_not_connected"}))

    def test_under_900px_photos_request_retake_before_any_reader(self):
        def unexpected(*args, **kwargs):
            self.fail("A rejected photo reached a reader")

        small = image(size=(899, 650))
        with running(CheckReaders(unexpected, unexpected)) as server:
            for side, parts in [
                ("contract", [("promise_text", b"sample"), ("contract_file", small)]),
                ("promise", [("promise_file", small), ("contract_file", self.png)]),
            ]:
                with self.subTest(document=side):
                    status, body, _ = request(server, parts=parts)
                    self.assertEqual((status, body["error"], body["needs_retake"]), (422, "needs_retake", True))
                    issue = body["issues"][0]
                    self.assertEqual((issue["document"], issue["code"]), (side, "low_resolution"))
                    self.assertEqual(issue["details"]["width"], 899)

    def test_reader_retake_reasons_return_422_and_skip_next_reader_and_engine(self):
        reasons = [
            ("blurry", "unreadable_file"),
            ("too_dark", "unreadable_file"),
            ("glare", "glare_detected"),
            ("cut_off", "unreadable_file"),
            ("page_missing", "unreadable_file"),
            ("too_small", "low_resolution"),
        ]
        for reason, code in reasons:
            with self.subTest(side="promise", reason=reason):
                def retake_promise(text=None, path=None, _code=code, _reason=reason):
                    reading = self.fixture.promise(text=text, path=path)
                    reading["quality"] = {
                        "needs_retake": True,
                        "page_count": 1,
                        "issues": [{
                            "code": _code,
                            "page": 1,
                            "message": f"Retake photo ({_reason}).",
                            "details": {"reason": _reason},
                        }],
                    }
                    return reading

                def unexpected_contract(path):
                    self.fail("Contract reader ran after promise requested a retake")

                with patch("api.check_server.check_readings", side_effect=AssertionError("Engine ran on retake")):
                    with running(CheckReaders(retake_promise, unexpected_contract)) as server:
                        status, body, _ = request(server, parts=[
                            ("promise_file", self.png), ("contract_file", self.png),
                        ])
                self.assertEqual((status, body["error"], body["needs_retake"]), (422, "needs_retake", True))
                self.assertEqual(body["issues"], [{
                    "code": code,
                    "document": "promise",
                    "page": 1,
                    "message": f"Retake photo ({reason}).",
                    "details": {"reason": reason},
                }])

            with self.subTest(side="contract", reason=reason):
                def retake_contract(path, _code=code, _reason=reason):
                    reading = self.fixture.contract(path)
                    reading["quality"] = {
                        "needs_retake": True,
                        "page_count": 1,
                        "issues": [{
                            "code": _code,
                            "page": 2,
                            "message": f"Retake photo ({_reason}).",
                            "details": {"reason": _reason},
                        }],
                    }
                    return reading

                with patch("api.check_server.check_readings", side_effect=AssertionError("Engine ran on retake")):
                    with running(CheckReaders(self.fixture.promise, retake_contract)) as server:
                        status, body, _ = request(server, parts=self.valid)
                self.assertEqual((status, body["error"], body["needs_retake"]), (422, "needs_retake", True))
                self.assertEqual(body["issues"], [{
                    "code": code,
                    "document": "contract",
                    "page": 2,
                    "message": f"Retake photo ({reason}).",
                    "details": {"reason": reason},
                }])

    def test_empty_reader_retake_issues_still_returns_422_with_fallback_issue(self):
        def retake_empty(text=None, path=None):
            reading = self.fixture.promise(text=text, path=path)
            reading["quality"] = {"needs_retake": True, "page_count": 1, "issues": []}
            return reading

        def unexpected_contract(path):
            self.fail("Contract reader ran after promise requested a retake")

        with patch("api.check_server.check_readings", side_effect=AssertionError("Engine ran on retake")):
            with running(CheckReaders(retake_empty, unexpected_contract)) as server:
                status, body, _ = request(server, parts=self.valid)
        self.assertEqual((status, body["error"], body["needs_retake"]), (422, "needs_retake", True))
        self.assertEqual(len(body["issues"]), 1)
        self.assertEqual(body["issues"][0]["document"], "promise")
        self.assertEqual(body["issues"][0]["code"], "unreadable_file")
        self.assertEqual(body["issues"][0]["page"], 1)
        self.assertTrue(body["issues"][0]["message"])

    def test_both_bad_documents_report_retake_together_before_any_reader_or_engine(self):
        dark_img = Image.new("RGB", (1000, 1200), (42, 40, 38))
        with io.BytesIO() as stream:
            dark_img.save(stream, format="PNG")
            dark_bytes = stream.getvalue()

        base = Image.new("RGB", (1200, 1600), (240, 239, 235))
        draw = ImageDraw.Draw(base)
        for y in range(140, 1000, 80):
            draw.rectangle((140, y, 1060, y + 36), fill=(25, 25, 25))
        blurry_img = base.filter(ImageFilter.GaussianBlur(radius=3.5))
        with io.BytesIO() as stream:
            blurry_img.save(stream, format="PNG")
            blurry_bytes = stream.getvalue()

        def unexpected(*args, **kwargs):
            self.fail("A reader ran on a rejected photo pair")

        with patch("api.check_server.check_readings", side_effect=AssertionError("Engine ran on retake")):
            with running(CheckReaders(unexpected, unexpected)) as server:
                status, body, _ = request(server, parts=[
                    ("promise_file", dark_bytes), ("contract_file", blurry_bytes),
                ])
        self.assertEqual((status, body["error"], body["needs_retake"]), (422, "needs_retake", True))
        by_doc = {issue["document"]: issue for issue in body["issues"]}
        self.assertEqual(set(by_doc), {"promise", "contract"})
        self.assertEqual(by_doc["promise"]["details"]["reason"], "too_dark")
        self.assertEqual(by_doc["contract"]["details"]["reason"], "blurry")

    def test_total_deadline_returns_504_and_stops_before_next_document(self):
        release = Event()
        started = Event()
        contract_called = Event()

        def slow_promise(text=None, path=None):
            started.set()
            release.wait(timeout=2)
            return self.fixture.promise(text=text)

        def contract(path):
            contract_called.set()
            return self.fixture.contract(path)

        readers = CheckReaders(slow_promise, contract)
        try:
            with running(readers, check_timeout=0.4) as server:
                status, body, _ = request(server, parts=self.valid)
                self.assertTrue(started.is_set())
                self.assertEqual((status, body), (504, {"error": "timeout"}))
                release.set()
        finally:
            release.set()
        self.assertFalse(contract_called.wait(timeout=0.2))


class ReadingsCacheTests(unittest.TestCase):
    def test_cache_is_persistent_model_scoped_and_restricted_to_invented_files(self):
        allowed = demo_inputs()
        known = (TESTSET / "promises/promise_001/promise.txt").read_text(encoding="utf-8").strip().encode()
        unknown = b"PRIVATE-UPLOAD-that-must-not-be-written"
        fixture = configured_readers(fake=True)
        calls = []

        def load():
            calls.append(1)
            return fixture.promise()

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "readings.sqlite3"
            cache = ReadingsCache(path, "model-a", allowed)
            expected = cache.read("promise", known, load)
            reopened = ReadingsCache(path, "model-a", allowed)
            self.assertEqual(reopened.read("promise", known, load), expected)
            changed_model = ReadingsCache(path, "model-b", allowed)
            self.assertEqual(changed_model.read("promise", known, load), expected)
            reopened.read("promise", unknown, load)
            reopened.read("promise", unknown, load)
            self.assertEqual(len(calls), 4)
            self.assertNotIn(unknown, path.read_bytes())

    def test_changing_reader_config_or_source_misses_cache(self):
        allowed = demo_inputs()
        known = (TESTSET / "promises/promise_001/promise.txt").read_text(encoding="utf-8").strip().encode()
        fixture = configured_readers(fake=True)
        fake_adapter_a = type("A", (), {"family": "gemini", "model_id": "g-1"})()
        fake_adapter_b = type("B", (), {"family": "anthropic", "model_id": "c-1"})()
        calls = []

        def load():
            calls.append(1)
            return fixture.promise()

        with tempfile.TemporaryDirectory() as temp:
            temp_repo = Path(temp) / "repo"
            for relpath in _READER_CACHE_FILES:
                target = temp_repo / relpath
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((REPO / relpath).read_bytes())

            with patch("api.reading_service._live_adapters", return_value=(fake_adapter_a, fake_adapter_b)):
                base_key = _live_model_key(repo=temp_repo, include_recruiter_facts=True, timeout_seconds=35)
                no_recruiter_key = _live_model_key(repo=temp_repo, include_recruiter_facts=False, timeout_seconds=35)
                timeout_key = _live_model_key(repo=temp_repo, include_recruiter_facts=True, timeout_seconds=60)
                (temp_repo / "api/reading_service.py").write_bytes(
                    (temp_repo / "api/reading_service.py").read_bytes() + b"\n# changed\n"
                )
                service_key = _live_model_key(repo=temp_repo, include_recruiter_facts=True, timeout_seconds=35)
                (temp_repo / "reader/prompts.py").write_bytes(
                    (temp_repo / "reader/prompts.py").read_bytes() + b"\n# prompt changed\n"
                )
                prompt_key = _live_model_key(repo=temp_repo, include_recruiter_facts=True, timeout_seconds=35)

            self.assertEqual(len({base_key, no_recruiter_key, timeout_key, service_key, prompt_key}), 5)

            db_path = Path(temp) / "readings.sqlite3"
            ReadingsCache(db_path, base_key, allowed).read("promise", known, load)
            ReadingsCache(db_path, base_key, allowed).read("promise", known, load)
            self.assertEqual(len(calls), 1)
            ReadingsCache(db_path, no_recruiter_key, allowed).read("promise", known, load)
            ReadingsCache(db_path, timeout_key, allowed).read("promise", known, load)
            ReadingsCache(db_path, service_key, allowed).read("promise", known, load)
            ReadingsCache(db_path, prompt_key, allowed).read("promise", known, load)
            self.assertEqual(len(calls), 5)


class CasePrivacyTests(unittest.TestCase):
    def setUp(self):
        self.fixture = configured_readers(fake=True)
        self.valid = [("promise_text", b"PRIVATE-PASTE"), ("contract_file", image())]

    def test_persisting_invented_case_separately_keeps_only_allowlisted_data(self):
        with running(self.fixture) as server:
            status, check, _ = request(server, parts=self.valid)
        self.assertEqual(status, 200)
        check["documents"]["promise"]["raw_upload"] = "PRIVATE-PASSPORT"
        check["facts"][0]["promise"]["source_text"] = "PRIVATE-QUOTE"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cases.db"
            create_case(check, SQLiteCaseStore(path),
                        worker_name="Invented Worker", recruiter_name="Invented Recruiter")
            self.assertNotIn(b"PRIVATE-", path.read_bytes())


if __name__ == "__main__":
    unittest.main()
