"""Offline privacy and fallback regressions for recruiter-message checks."""

from __future__ import annotations

from contextlib import contextmanager
import json
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen

from api.check_server import CheckServer, DEFAULT_ORIGIN
from api.reading_service import configured_readers
from api.scam_check import (
    KariaaSignal,
    UpstreamUnavailable,
    check_message,
    check_kariaa,
    redact_for_kariaa,
)


class ScamCheckTests(unittest.TestCase):
    @contextmanager
    def _server(self):
        with CheckServer(("127.0.0.1", 0), configured_readers(fake=True), frozenset({DEFAULT_ORIGIN})) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                yield server
            finally:
                server.shutdown()
                thread.join()

    def _message_request(self, server: CheckServer, parts: list[tuple[str, bytes]]):
        boundary = "MessageCheckBoundary"
        body = bytearray()
        for name, value in parts:
            disposition = f'Content-Disposition: form-data; name="{name}"'
            body.extend(f"--{boundary}\r\n{disposition}\r\n\r\n".encode())
            body.extend(value)
            body.extend(b"\r\n")
        body.extend(f"--{boundary}--\r\n".encode())
        request = Request(f"http://127.0.0.1:{server.server_port}/api/message-check", data=bytes(body), headers={
            "Origin": DEFAULT_ORIGIN, "Content-Type": f"multipart/form-data; boundary={boundary}",
        })
        with urlopen(request) as response:
            return response.status, json.loads(response.read()), response.headers

    def test_message_endpoint_keeps_cors_and_no_store_rules(self):
        with self._server() as server:
            status, payload, headers = self._message_request(server, [
                ("message_text", b"Give your original passport to our agent."), ("consent", b"false"),
            ])
        self.assertEqual(status, 200)
        self.assertEqual(payload["kariaa_status"], "not_sent")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Access-Control-Allow-Origin"], DEFAULT_ORIGIN)

    def test_redaction_removes_contact_identity_and_link_paths_but_keeps_fee(self):
        message = (
            "Pay Rs 50,000. Fee Rs 3,000. Call +91 ९८७६५ ४३२१० or ٠١٢٣٤٥٦٧٨٩. "
            "Email worker@gmail.com. Passport no A1234567. Aadhaar 1234 5678 9012. "
            "See https://jobs.example.test/path?token=private."
        )
        redacted = redact_for_kariaa(message)
        self.assertIn("Rs 50,000", redacted)
        self.assertIn("Rs 3,000", redacted)
        self.assertIn("[phone removed]", redacted)
        self.assertIn("[email removed]", redacted)
        self.assertIn("[ID removed]", redacted)
        self.assertIn("[link:jobs.example.test]", redacted)
        for private in ("gmail.com", "A1234567", "1234 5678 9012", "/path", "token=private"):
            self.assertNotIn(private, redacted)

    def test_without_consent_does_not_call_kariaa_and_local_rules_still_run(self):
        called = False

        def kariaa(_: str):
            nonlocal called
            called = True
            return []

        result = check_message("Give your original passport to our agent.", consent=False, kariaa=kariaa)
        self.assertFalse(called)
        self.assertEqual(result["kariaa_status"], "not_sent")
        self.assertEqual(result["warnings"][0]["code"], "original_passport_demand")

    def test_without_consent_does_not_send_hindi_for_translation(self):
        translated = False

        def translator(**_):
            nonlocal translated
            translated = True
            return "unused"

        check_message("Hindi message", consent=False, translator=translator)
        self.assertFalse(translated)

    def test_fixture_mode_has_no_translation_or_kariaa_network_call(self):
        result = check_message(
            "This invented message is longer than thirty characters.", consent=True, fixture_mode=True,
            translator=lambda **_: self.fail("fixture mode translated"),
            kariaa=lambda _: self.fail("fixture mode called Kariaa"),
        )
        self.assertEqual(result["kariaa_status"], "not_sent")

    def test_original_passport_demand_has_quoted_line_and_ilo_source(self):
        result = check_message("Give your original passport to our agent.", consent=False)
        warning = result["warnings"][0]
        self.assertEqual(warning["quote"], "Give your original passport to our agent.")
        self.assertEqual(warning["quote_source"], "original_message")
        self.assertEqual(warning["source"]["title"].split(",")[0], "ILO indicators of forced labour")

    def test_passport_negation_and_copy_are_not_demands(self):
        for message in ("We never keep your passport.", "Please bring a passport copy for the visa form."):
            with self.subTest(message=message):
                result = check_message(message, consent=False)
                self.assertFalse(any(item["code"] == "original_passport_demand" for item in result["warnings"]))

    def test_personal_email_is_a_local_rule_before_redaction(self):
        result = check_message("Send your CV to recruiter@yahoo.com", consent=False)
        self.assertEqual(result["warnings"][0]["code"], "personal_email_address")
        self.assertIn("recruiter@yahoo.com", result["warnings"][0]["quote"])

    def test_hindi_uses_translation_for_local_rules(self):
        translated = "Give your original passport to our agent."
        result = check_message(
            "Apna original passport agent ko de do.", consent=True,
            translator=lambda **_: translated,
            kariaa=lambda _: [],
        )
        self.assertEqual(result["warnings"][0]["quote_source"], "english_translation")

    def test_kariaa_down_keeps_local_results_and_marks_could_not_check(self):
        result = check_message(
            "Give your original passport to our agent.", consent=True,
            kariaa=lambda _: (_ for _ in ()).throw(UpstreamUnavailable()),
        )
        self.assertEqual(result["state"], "could_not_check")
        self.assertEqual(result["kariaa_status"], "could_not_check")
        self.assertEqual(result["warnings"][0]["origin"], "SameDeal")

    def test_kariaa_evidence_is_mapped_to_worker_line_without_returning_free_text(self):
        result = check_message(
            "Pay a fee before travel.\nCall +91 9876543210.", consent=True,
            kariaa=lambda redacted: [KariaaSignal("upfront_fee", "high", "Pay a fee before travel.")],
        )
        warning = result["warnings"][0]
        self.assertEqual((warning["origin"], warning["quote"]), ("Kariaa", "Pay a fee before travel."))
        self.assertNotIn("9876543210", redact_for_kariaa("Call +91 9876543210."))

    def test_malformed_kariaa_reply_becomes_could_not_check(self):
        responses = iter([
            ({"result": {}}, "session"),
            ({}, "session"),
            ({"result": {"structuredContent": {"risk": "high", "signals": "not-a-list"}}}, "session"),
        ])
        with patch("api.scam_check._json_rpc", side_effect=lambda *_, **__: next(responses)):
            with self.assertRaises(UpstreamUnavailable):
                check_kariaa("This invented job message has enough characters for Kariaa.")

    def test_kariaa_without_a_session_header_still_uses_the_documented_tool(self):
        responses = iter([
            ({"result": {}}, None), ({}, None),
            ({"result": {"structuredContent": {"risk": "elevated", "signals": [{
                "code": "upfront_fee", "severity": "high", "evidence": "Pay a fee",
            }]}}}, None),
        ])
        with patch("api.scam_check._json_rpc", side_effect=lambda *_, **__: next(responses)):
            signals = check_kariaa("This invented job message has enough characters for Kariaa.")
        self.assertEqual(signals, [KariaaSignal("upfront_fee", "high", "Pay a fee")])

    def test_translation_failure_does_not_prevent_original_local_rule(self):
        result = check_message(
            "Give your original passport to our agent.", consent=True,
            translator=lambda **_: (_ for _ in ()).throw(UpstreamUnavailable()),
        )
        self.assertEqual(result["state"], "could_not_check")
        self.assertEqual(result["warnings"][0]["code"], "original_passport_demand")

    def test_no_signs_has_no_safety_claim(self):
        result = check_message("Work as a cook. Salary Rs 30000 per month.", consent=False)
        self.assertEqual(result["state"], "no_signs_found")
        self.assertIn("does not mean", result["no_signs_notice"])
        self.assertIn("safe", result["no_signs_notice"])


if __name__ == "__main__":
    unittest.main()
