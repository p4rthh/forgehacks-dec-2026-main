"""Many visitors at once (#111): Gemini's requests a minute, and a visitor who closes the page.

No model is called: the live readers run with stand-in adapters, and the stand-in Gemini
answers 429 above its limit, as the free tier does above 15 requests a minute.
"""

from contextlib import redirect_stderr
from dataclasses import replace
import io
import socket
from threading import Event, Lock, Timer
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from api.limits import DEFAULT_GEMINI_PER_MINUTE, Limits, MinuteBudget, limits_from_env
from api.reading_service import CheckReaders, _live_contract, _live_promise
from api.test_check_server import BOUNDARY, image, multipart, request, running
from api.test_live_readers import GEMINI, fake_models, status
from reader.schema import ALL_FACT_NAMES, RawFactExtraction


class MinuteBudgetTests(unittest.TestCase):
    def setUp(self):
        self.now = [0.0]
        self.budget = MinuteBudget(15, clock=lambda: self.now[0])

    def check(self):
        places = self.budget.hold(2)
        if places is not None:
            self.assertTrue(places.take() and places.take())
            places.release()
        return places is not None

    def test_seven_checks_fit_in_a_minute_and_the_eighth_waits_for_the_next(self):
        self.assertEqual([self.check() for _ in range(8)], [True] * 7 + [False])
        self.now[0] = 59.9
        self.assertFalse(self.check())
        self.now[0] = 60.0
        self.assertEqual([self.check() for _ in range(8)], [True] * 7 + [False])

    def test_places_held_and_not_used_are_given_back(self):
        held = [self.budget.hold(2) for _ in range(7)]
        self.assertIsNone(self.budget.hold(2))
        held[0].take()
        held[0].release()
        self.assertIsNotNone(self.budget.hold(2))

    def test_a_retry_takes_a_place_only_while_the_minute_has_one(self):
        places = self.budget.hold(15)
        for _ in range(15):
            self.assertTrue(places.take())
        self.assertFalse(places.take(retry=True))
        self.now[0] = 60.0
        self.assertTrue(places.take(retry=True))

    def test_a_retry_never_uses_the_place_held_for_the_next_call(self):
        budget = MinuteBudget(2, clock=lambda: 0.0)
        places = budget.hold(2)
        places.take()
        self.assertFalse(places.take(retry=True))
        self.assertTrue(places.take())
        self.assertEqual((places.left, len(budget._made)), (0, 2))

    def test_a_check_waits_while_places_held_may_still_be_given_back(self):
        budget = MinuteBudget(2)
        held = budget.hold(2)
        held.take()
        Timer(0.2, held.release).start()
        self.assertIsNotNone(budget.hold(1, wait=5))

    def test_it_waits_for_a_place_that_is_due_and_not_for_one_that_is_not(self):
        budget = MinuteBudget(2, window=0.3)
        places = budget.hold(2)
        places.take()
        places.take()
        started = monotonic()
        self.assertIsNone(budget.hold(2, wait=0.05))  # none before 0.3 s: say so at once
        self.assertLess(monotonic() - started, 0.04)
        self.assertIsNotNone(budget.hold(2, wait=2))
        self.assertGreater(monotonic() - started, 0.2)

    def test_the_default_is_the_free_tier_and_it_can_be_set(self):
        self.assertEqual(limits_from_env({}).gemini.limit, DEFAULT_GEMINI_PER_MINUTE)
        self.assertEqual(limits_from_env({"SAMEDEAL_GEMINI_PER_MINUTE": "1000"}).gemini.limit, 1000)
        with self.assertRaises(ValueError):
            limits_from_env({"SAMEDEAL_GEMINI_PER_MINUTE": "1"})  # no check could ever run


class FreeTier:
    """A stand-in Gemini that answers 429 above `limit` requests in any `window` seconds."""

    def __init__(self, models, limit: int, window: float) -> None:
        self.limit, self.window, self.asked, self.refused = limit, window, [], 0
        self._lock, self._adapter = Lock(), models.adapter

    def adapter(self, model):
        inner, tier = self._adapter(model), self

        class Counted:
            last_call_meta = None

            def read_document(self, *args, **kwargs):
                if model.provider == "gemini":
                    with tier._lock:
                        now = monotonic()
                        tier.asked.append(now)
                        if sum(1 for at in tier.asked if now - at < tier.window) > tier.limit:
                            tier.refused += 1
                            raise status(429)
                answer = inner.read_document(*args, **kwargs)
                # A term each side states, so that the check goes on to the contract.
                answer["probation_days"] = RawFactExtraction(
                    fact="probation_days", status="cannot_verify", unit=model.name)
                assert set(answer) == set(ALL_FACT_NAMES)
                return answer

        return Counted()


class ServiceUnderTheLimitTests(unittest.TestCase):
    parts = [("promise_text", b"Invented promise: salary 1500 SAR"), ("contract_file", image(size=(1200, 900)))]

    def eight_checks(self, server):
        with redirect_stderr(io.StringIO()):
            return [(response[0], (response[1] or {}).get("error")) for response in
                    (request(server, parts=self.parts) for _ in range(8))]

    def serve(self, gemini, *, limit=15, window=60.0, behaviour=None):
        with fake_models(behaviour, backup=False) as models:
            tier = FreeTier(models, limit, window)
            with patch("api.reading_service._adapter", tier.adapter), \
                    running(CheckReaders(_live_promise, _live_contract), limits=Limits(gemini=gemini)) as server:
                yield server, tier

    def test_without_the_count_the_eighth_visitor_of_a_minute_sees_a_failed_check(self):
        for server, tier in self.serve(None):
            self.assertEqual(self.eight_checks(server), [(200, None)] * 7 + [(502, "reader_failed")])
            self.assertEqual(tier.refused, 1)

    def test_with_it_the_eighth_is_told_the_service_is_busy_and_nothing_is_asked(self):
        for server, tier in self.serve(MinuteBudget(15)):
            self.assertEqual(self.eight_checks(server), [(200, None)] * 7 + [(503, "service_busy")])
            self.assertEqual((len(tier.asked), tier.refused), (14, 0))

    def test_a_check_waits_for_a_place_that_is_nearly_due(self):
        for server, tier in self.serve(MinuteBudget(4, window=1.5), limit=4, window=1.5):
            self.assertEqual(self.eight_checks(server), [(200, None)] * 8)
            self.assertEqual(tier.refused, 0)

    def test_a_days_limit_is_not_waited_for_or_tried_again(self):
        for server, tier in self.serve(MinuteBudget(15), behaviour={GEMINI: status(429)}):
            started = monotonic()
            with redirect_stderr(io.StringIO()):
                response = request(server, parts=self.parts)
            self.assertEqual((response[0], response[1]["error"]), (502, "reader_failed"))
            self.assertLess(monotonic() - started, 3)
            self.assertEqual(len(tier.asked), 1)

    def test_a_retry_is_not_made_into_a_full_minute(self):
        for server, tier in self.serve(MinuteBudget(2), behaviour={GEMINI: status(500)}):
            with redirect_stderr(io.StringIO()):
                request(server, parts=self.parts)
            # One place is the contract's, so the promise's call has none to be retried in.
            self.assertEqual(len(tier.asked), 1)

    def test_with_room_in_the_minute_the_call_is_retried(self):
        for server, tier in self.serve(MinuteBudget(3), behaviour={GEMINI: status(500)}):
            with redirect_stderr(io.StringIO()):
                request(server, parts=self.parts)
            self.assertEqual(len(tier.asked), 2)


class WalkAwayTests(unittest.TestCase):
    """A visitor who closes the page must not keep a place taken."""

    parts = [("promise_text", b"Invented promise"), ("contract_file", image())]

    def setUp(self):
        self.reading_promise, self.go_on = Event(), Event()
        self.contracts_read = 0

        def reading():
            facts = [{"fact": "basic_pay", "status": "cannot_verify", "value": None, "unit": None,
                      "source_text": "Invented clause", "page": None, "reading_a": 1, "reading_b": 2}]
            return {"language_hint": "en", "page_count": 1, "model_a": "test:a", "model_b": "test:b",
                    "quality": {"needs_retake": False, "page_count": 1, "issues": []}, "facts": facts, "notes": []}

        def promise(text=None, path=None):
            self.reading_promise.set()
            self.go_on.wait(10)
            return reading()

        def contract(path):
            self.contracts_read += 1
            return reading()

        self.readers = CheckReaders(promise, contract, invented=True)

    def send(self, server):
        body = multipart(self.parts)
        visitor = socket.create_connection(("127.0.0.1", server.server_port), timeout=10)
        visitor.sendall(
            f"POST /api/checks HTTP/1.1\r\nHost: test\r\nContent-Type: multipart/form-data; boundary={BOUNDARY}\r\n"
            f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        self.assertTrue(self.reading_promise.wait(10))
        return visitor

    def places_free(self, server):
        until = monotonic() + 10
        while monotonic() < until:
            if server.check_slots._value == server.limits.concurrent_checks:
                return True
            sleep(0.02)
        return False

    def test_after_the_visitor_has_gone_the_contract_is_not_read_and_the_place_is_free(self):
        errors = io.StringIO()
        with redirect_stderr(errors), running(self.readers, limits=Limits(concurrent_checks=1)) as server:
            self.send(server).close()
            sleep(0.2)
            self.go_on.set()
            self.assertTrue(self.places_free(server))
            self.assertEqual(self.contracts_read, 0)
        self.assertEqual(errors.getvalue(), "")

    def test_a_visitor_who_leaves_while_waiting_for_the_minute_is_not_read_for(self):
        budget = MinuteBudget(2, window=2.0)
        live = replace(self.readers, invented=False)  # only live readers are counted
        earlier = budget.hold(2)
        earlier.take()
        earlier.take()
        with redirect_stderr(io.StringIO()), \
                running(live, limits=Limits(concurrent_checks=1, gemini=budget)) as server:
            body = multipart(self.parts)
            visitor = socket.create_connection(("127.0.0.1", server.server_port), timeout=10)
            visitor.sendall(
                f"POST /api/checks HTTP/1.1\r\nHost: test\r\nContent-Type: multipart/form-data; "
                f"boundary={BOUNDARY}\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body)
            sleep(0.3)  # the check is waiting for the minute
            visitor.close()
            self.assertTrue(self.places_free(server))
            self.assertFalse(self.reading_promise.is_set())
        self.assertEqual(budget._held, 0)

    def test_a_visitor_who_waits_gets_the_answer(self):
        with running(self.readers, limits=Limits(concurrent_checks=1)) as server:
            with self.send(server) as visitor:
                sleep(0.2)
                self.go_on.set()
                answer = b""
                while chunk := visitor.recv(65536):
                    answer += chunk
            self.assertTrue(answer.startswith(b"HTTP/1.0 200"), answer[:80])
            self.assertEqual(self.contracts_read, 1)


if __name__ == "__main__":
    unittest.main()
