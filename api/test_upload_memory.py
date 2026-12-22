"""Large uploads at once cannot use up the host's memory (#19)."""

from threading import Lock, Thread
import time
import unittest
from unittest.mock import patch

from api import check_server
from api.limits import Limits, UploadBudget, VisitorLimit, limits_from_env
from api.reading_service import configured_readers
from api.test_check_server import image, request, running


class UploadBudgetTests(unittest.TestCase):
    def test_the_budget_is_shared_and_one_address_cannot_take_all_of_it(self) -> None:
        budget = UploadBudget(100, per_visitor=60)
        self.assertTrue(budget.take("a", 60))
        self.assertFalse(budget.take("a", 1))
        self.assertTrue(budget.take("b", 40))
        self.assertFalse(budget.take("c", 1))
        budget.give("a", 60)
        self.assertTrue(budget.take("c", 60))
        budget.give("b", 40)
        budget.give("c", 60)
        self.assertEqual(budget.used, 0)

    def test_the_setting_must_fit_at_least_one_request(self) -> None:
        self.assertEqual(limits_from_env({}).upload_bytes, 80 * 1024 * 1024)
        self.assertEqual(limits_from_env({"SAMEDEAL_MAX_UPLOAD_MB": "200"}).upload_bytes, 200 * 1024 * 1024)
        with self.assertRaises(ValueError):
            limits_from_env({"SAMEDEAL_MAX_UPLOAD_MB": "20"})
        self.assertGreaterEqual(21 * 1024 * 1024, check_server.MAX_BODY_BYTES)


class ServerUploadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.readers = configured_readers(fake=True)
        self.valid = [("promise_text", b"Invented promise"), ("contract_file", image())]

    def settled(self, budget: UploadBudget) -> int:
        """The bytes are given back just after the reply is sent, so allow a moment."""
        deadline = time.monotonic() + 2
        while budget.used and time.monotonic() < deadline:
            time.sleep(0.01)
        return budget.used

    def test_an_upload_over_the_budget_is_told_the_service_is_busy(self) -> None:
        with running(self.readers) as server:
            budget = server.upload_budget
            others = ("first", "second")  # no one address can fill it alone
            for other in others:
                self.assertTrue(budget.take(other, budget.total // 2 - 50))
            status, body, _ = request(server, parts=self.valid)
            self.assertEqual((status, body), (503, {"error": "service_busy"}))
            for other in others:
                budget.give(other, budget.total // 2 - 50)
            self.assertEqual(request(server, parts=self.valid)[0], 200)
            self.assertEqual(self.settled(budget), 0)

    def test_every_outcome_gives_its_bytes_back(self) -> None:
        with running(self.readers) as server:
            for parts in (self.valid, [("promise_text", b"Invented promise")], [("nonsense", b"x")]):
                request(server, parts=parts)
                self.assertEqual(self.settled(server.upload_budget), 0)

    def test_a_refused_visitor_is_never_held(self) -> None:
        with running(self.readers, limits=Limits(visitors=VisitorLimit(1))) as server:
            self.assertEqual(request(server, parts=self.valid)[0], 200)
            with patch.object(server.upload_budget, "take") as take:
                status, body, _ = request(server, parts=self.valid)
            self.assertEqual((status, body), (429, {"error": "rate_limited"}))
            take.assert_not_called()

    def test_forms_are_parsed_one_at_a_time(self) -> None:
        parse = check_server._parse_form
        lock = Lock()
        now, most = [0], [0]

        def slow(*args, **kwargs):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            time.sleep(0.1)
            with lock:
                now[0] -= 1
            return parse(*args, **kwargs)

        with patch.object(check_server, "_parse_form", slow), running(self.readers) as server:
            callers = [Thread(target=request, args=(server,), kwargs={"parts": self.valid}) for _ in range(3)]
            for caller in callers:
                caller.start()
            for caller in callers:
                caller.join()
        self.assertEqual(most[0], 1)


if __name__ == "__main__":
    unittest.main()
