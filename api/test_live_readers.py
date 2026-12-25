"""Offline tests of the live reader wiring with fake models (#6). No network, no keys."""

from contextlib import contextmanager, redirect_stderr, redirect_stdout
from http.client import IncompleteRead, RemoteDisconnected
import io
import json
import os
from pathlib import Path
import re
from ssl import SSLCertVerificationError, SSLError
import tempfile
from threading import Event, Lock
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from agent import config as agent_config
from agent.capture import capture
from api import check_server, live_smoke, reading_service
from api.check_server import CHECK_TIMEOUT_SECONDS
from api.formats import FACT_NAMES
from api.limits import DEFAULT_DAILY_LIVE_CHECKS
from api.reading_service import (
    BACKUP_ENV, BACKUP_READERS, MODEL_TIMEOUT_SECONDS, PRIMARY_READERS,
    CheckReaders, LiveModel, _live_contract, _live_model_key, _live_promise, configured_readers,
)
from api.test_check_server import DEFAULT_ORIGIN, MULTIPART, image, multipart, request, running
from reader.schema import ALL_FACT_NAMES, RawFactExtraction

GEMINI = "gemini:gemini-3.5-flash-lite"
DEEPSEEK = "adaption:deepseek-v4.1-flash-1017"
GLM = "adaption:glm-5.3-flash"


def status(code: int) -> HTTPError:
    return HTTPError("https://invented.invalid", code, "invented", {}, None)


class Models:
    """Fake models. behaviour[(name, mode)] is an exception to raise or seconds to take."""

    def __init__(self, behaviour: dict | None = None) -> None:
        self.behaviour = behaviour or {}
        self.calls: list[tuple[str, str]] = []
        self.release = Event()
        self._lock = Lock()

    def adapter(self, model: LiveModel):
        models = self

        class Fake:
            last_call_meta = None

            def read_document(self, pages, mode, language_hint="ar", document_kind="contract"):
                with models._lock:
                    models.calls.append((model.name, mode))
                    act = models.behaviour.get((model.name, mode), models.behaviour.get(model.name))
                    if isinstance(act, list):  # one entry for each call, then it answers
                        act = act.pop(0) if act else None
                if isinstance(act, BaseException):
                    raise act
                if act == "hang":
                    models.release.wait(10)
                    raise TimeoutError
                if act:
                    sleep(act)
                self.last_call_meta = {"usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0}}
                # The unit of an unstated fact is unused, so it can say which model answered.
                # One term it cannot settle, so that the check finds something to compare.
                return {
                    name: RawFactExtraction(
                        fact=name, status="cannot_verify" if name == "probation_days" else "not_stated",
                        unit=model.name,
                    )
                    for name in ALL_FACT_NAMES
                }

        return Fake()


NORMAL_CALLS = [(DEEPSEEK, "via_english"), (GEMINI, "direct_original")]
BACKUP_CALLS = [(DEEPSEEK, "direct_original"), (GLM, "via_english")]


@contextmanager
def fake_models(behaviour: dict | None = None, *, timeout: float = 5, backup: bool = True):
    models = Models(behaviour)
    with (
        patch("api.reading_service._adapter", models.adapter),
        patch("api.reading_service.model_timeout_seconds", lambda: timeout),
        patch.dict(os.environ, {BACKUP_ENV: "1" if backup else ""}),
        patch("api.reading_service.RETRY_PAUSES_SECONDS", (0.01, 0.01)),
        patch("api.reading_service.LATE_503_PAUSE_SECONDS", 0.01),
    ):
        try:
            yield models
        finally:
            models.release.set()


def contract_reading():
    with tempfile.TemporaryDirectory() as directory, redirect_stderr(io.StringIO()):
        path = Path(directory) / "contract.png"
        path.write_bytes(image(size=(1200, 900)))
        return _live_contract(path)


def promise_reading():
    with redirect_stderr(io.StringIO()):
        return _live_promise(text="Invented promise: salary 1500 SAR")


class BackupTests(unittest.TestCase):
    def test_both_documents_are_read_by_the_primary_pair(self):
        for read in (contract_reading, promise_reading):
            with self.subTest(read=read.__name__), fake_models() as models:
                reading = read()
                self.assertEqual((reading["model_a"], reading["model_b"]), (GEMINI, DEEPSEEK))
                self.assertCountEqual(models.calls, NORMAL_CALLS)

    def test_gemini_down_uses_the_backup_pair_and_names_it(self):
        down = (status(429), status(503), status(500), URLError("invented"), TimeoutError(), ConnectionResetError())
        for error in down:
            for read in (contract_reading, promise_reading):
                with self.subTest(error=repr(error), read=read.__name__), fake_models({GEMINI: error}) as models:
                    reading = read()
                    self.assertEqual((reading["model_a"], reading["model_b"]), (DEEPSEEK, GLM))
                    code = getattr(error, "code", 0)
                    attempts = 1 if isinstance(error, TimeoutError) or code == 429 else 4 if code == 503 else 3
                    self.assertEqual(models.calls.count((GEMINI, "direct_original")), attempts)
                    self.assertTrue(set(BACKUP_CALLS) <= set(models.calls))

    def test_a_gemini_call_past_the_time_limit_uses_the_backup_pair(self):
        with fake_models({GEMINI: "hang"}, timeout=0.3):
            started = monotonic()
            reading = contract_reading()
        self.assertEqual(reading["model_a"], DEEPSEEK)
        self.assertLess(monotonic() - started, 5)

    def test_other_gemini_failures_are_errors_and_call_no_backup(self):
        for error in (status(400), status(403), ValueError("cut off"), RuntimeError("Missing backend API key for X")):
            with self.subTest(error=repr(error)), fake_models({GEMINI: error}) as models:
                with self.assertRaises(type(error)):
                    contract_reading()
                self.assertNotIn(BACKUP_CALLS[0], models.calls)

    def test_a_failed_second_reading_is_an_error_and_calls_no_backup(self):
        with fake_models({DEEPSEEK: RuntimeError("rate limited (HTTP 429)")}) as models:
            with self.assertRaises(RuntimeError):
                contract_reading()
        self.assertCountEqual(models.calls, NORMAL_CALLS)

    def test_backup_down_too_is_an_error_never_a_reading(self):
        for model, mode in BACKUP_CALLS:
            behaviour = {GEMINI: status(503), (model, mode): status(503)}
            with self.subTest(model=model), fake_models(behaviour):
                with self.assertRaises(HTTPError):
                    contract_reading()

    def test_an_expired_check_starts_no_backup_calls(self):
        token = reading_service.check_deadline.set(monotonic() - 1)
        try:
            with fake_models({GEMINI: status(503)}) as models, self.assertRaises(TimeoutError):
                contract_reading()
        finally:
            reading_service.check_deadline.reset(token)
        self.assertNotIn(BACKUP_CALLS[0], models.calls)

    def test_with_the_setting_off_a_gemini_failure_is_its_own_error(self):
        for error in (status(429), status(503), URLError("invented"), TimeoutError()):
            for read in (contract_reading, promise_reading):
                with self.subTest(error=repr(error), read=read.__name__):
                    with fake_models({GEMINI: error}, backup=False) as models:
                        with self.assertRaises(type(error)) as raised:
                            read()
                    self.assertIs(raised.exception, error)
                    self.assertNotIn(BACKUP_CALLS[0], models.calls)
                    self.assertNotIn(BACKUP_CALLS[1], models.calls)

    def test_with_the_setting_off_both_documents_are_still_read(self):
        for read in (contract_reading, promise_reading):
            with self.subTest(read=read.__name__), fake_models(backup=False) as models:
                reading = read()
                self.assertEqual((reading["model_a"], reading["model_b"]), (GEMINI, DEEPSEEK))
                self.assertCountEqual(models.calls, NORMAL_CALLS)

    def test_the_backup_is_off_unless_the_setting_is_1(self):
        for value, expected in ((None, False), ("", False), ("0", False), ("true", False), ("1", True)):
            environ = {} if value is None else {BACKUP_ENV: value}
            with self.subTest(value=value), patch.dict(os.environ, environ, clear=True):
                self.assertIs(reading_service.backup_enabled(), expected)

    def test_the_agent_sees_the_readings_of_the_pair_that_answered(self):
        with fake_models({GEMINI: status(503)}), capture() as readings:
            contract_reading()
        self.assertEqual(
            {mode: reading["basic_pay"].unit for mode, reading in readings.items()},
            {"direct_original": DEEPSEEK, "via_english": GLM},
        )

    def test_a_same_company_pair_is_refused_before_any_call(self):
        same = (
            LiveModel("adaption", "deepseek-v4.1-flash-1017"), LiveModel("adaption", "deepseek-v4.1-flash-1017"),
        )
        gemma = (LiveModel("gemini", "gemini-3.5-flash-lite"), LiveModel("adaption", "gemma-4-31b"))
        for pair in (same, gemma):
            with self.subTest(pair=pair), fake_models() as models:
                with patch("api.reading_service.PRIMARY_READERS", pair), self.assertRaises(ValueError):
                    contract_reading()
                self.assertEqual(models.calls, [])

    def test_each_configured_pair_is_two_companies(self):
        for pair in (PRIMARY_READERS, BACKUP_READERS):
            companies = {agent_config.company_of(model.model_id) for model in pair}
            self.assertEqual(len(companies - {None}), 2, pair)

    def test_the_cache_key_changes_with_the_models_and_settings(self):
        changed = (LiveModel("adaption", "glm-5.3-flash"), BACKUP_READERS[1])
        with patch.dict(os.environ, {BACKUP_ENV: ""}):
            keys = {_live_model_key()}
            for name, value in (("PRIMARY_READERS", (PRIMARY_READERS[0], changed[0])), ("BACKUP_READERS", changed)):
                with patch(f"api.reading_service.{name}", value):
                    keys.add(_live_model_key())
            with patch.dict(os.environ, {BACKUP_ENV: "1"}):
                keys.add(_live_model_key())
        self.assertEqual(len(keys), 4)

    def test_the_disagreement_agent_is_off_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(agent_config.enabled())
            self.assertIsNone(configured_readers(fake=False).agent)


class DeadlineWiringTests(unittest.TestCase):
    def test_the_server_tells_the_readers_when_the_check_expires(self):
        seen = []
        fixture = configured_readers(fake=True)

        def promise(text=None, path=None):
            seen.append(reading_service.check_deadline.get())
            return fixture.promise(text=text)

        def contract(path):
            seen.append(reading_service.check_deadline.get())
            return fixture.contract(path)

        started = monotonic()
        parts = [("promise_text", b"Invented promise"), ("contract_file", image(size=(1200, 900)))]
        with running(CheckReaders(promise, contract, invented=True), check_timeout=30) as server:
            self.assertEqual(request(server, parts=parts)[0], 200)
        self.assertEqual(len(seen), 2)
        for deadline in seen:
            self.assertTrue(started + 30 <= deadline <= monotonic() + 30)


class RetryTests(unittest.TestCase):
    """More tries after a server fault or a lost connection, a later one after a quick 503, and never otherwise."""

    faults = (
        status(500), status(502), status(503), status(504), URLError("invented"),
        ConnectionResetError(), BrokenPipeError(), RemoteDisconnected(), IncompleteRead(b""), SSLError(),
    )

    def test_one_fault_is_retried_and_the_second_answer_is_used(self):
        for model, mode in NORMAL_CALLS:
            for fault in self.faults:
                with self.subTest(model=model, fault=repr(fault)):
                    with fake_models({model: [fault]}, backup=False) as models:
                        reading = contract_reading()
                    self.assertEqual((reading["model_a"], reading["model_b"]), (GEMINI, DEEPSEEK))
                    self.assertEqual(models.calls.count((model, mode)), 2)
                    self.assertEqual(len(models.calls), 3)

    def test_two_faults_are_retried_and_the_third_answer_is_used(self):
        for model, mode in NORMAL_CALLS:
            for fault in self.faults:
                with self.subTest(model=model, fault=repr(fault)):
                    with fake_models({model: [fault, fault]}, backup=False) as models:
                        reading = contract_reading()
                    self.assertEqual((reading["model_a"], reading["model_b"]), (GEMINI, DEEPSEEK))
                    self.assertEqual(models.calls.count((model, mode)), 3)
                    self.assertEqual(len(models.calls), 4)

    def test_only_a_503_gets_a_fourth_try(self):
        for model, mode in NORMAL_CALLS:
            for code, tries in ((500, 3), (502, 3), (504, 3), (503, 4)):
                with self.subTest(model=model, code=code), fake_models({model: status(code)}, backup=False) as models:
                    with self.assertRaises(HTTPError):
                        contract_reading()
                    self.assertEqual(models.calls.count((model, mode)), tries)

    def test_the_fourth_try_after_503s_is_used_when_it_answers(self):
        for model, mode in NORMAL_CALLS:
            faults = [status(503), status(503), status(503)]
            with self.subTest(model=model), fake_models({model: faults}, backup=False) as models:
                reading = contract_reading()
            self.assertEqual((reading["model_a"], reading["model_b"]), (GEMINI, DEEPSEEK))
            self.assertEqual(models.calls.count((model, mode)), 4)

    def test_the_fourth_try_needs_a_quick_503_and_time_for_it(self):
        def run(durations, **options):
            return self._clocked_fault(durations=durations, limit=45.0, **options)

        self.assertEqual(run((3.0, 3.0, 3.0, 3.0)), (4, [1.0, 3.0, 10.0]))
        # The third 503 took too long to come back.
        self.assertEqual(run((3.0, 3.0, 10.5)), (3, [1.0, 3.0]))
        # It was quick, but 10 more seconds do not fit in the call's limit.
        self.assertEqual(run((15.0, 15.0, 2.0)), (3, [1.0, 3.0]))
        # Nor in what the check has left.
        self.assertEqual(run((3.0, 3.0, 3.0), check_remaining=20.0), (3, [1.0, 3.0]))

    def test_nothing_else_is_retried(self):
        never = (
            status(429), status(400), status(403), TimeoutError(), URLError(TimeoutError()),
            ValueError("cut off, refused or not JSON"), RuntimeError("rate limited (HTTP 429)"),
        )
        for model, mode in NORMAL_CALLS:
            for error in never:
                with self.subTest(model=model, error=repr(error)):
                    with fake_models({model: [error]}, backup=False) as models:
                        with self.assertRaises(type(error)):
                            contract_reading()
                    self.assertEqual(models.calls.count((model, mode)), 1)

    def test_what_fails_on_a_retry_is_not_retried_again(self):
        for prefix, expected_calls in (([status(503)], 2), ([status(503), status(503)], 3)):
            for final in (status(429), TimeoutError(), ValueError("bad reply")):
                with self.subTest(attempt=expected_calls, final=repr(final)):
                    with fake_models({DEEPSEEK: [*prefix, final]}, backup=False) as models:
                        with self.assertRaises(type(final)):
                            contract_reading()
                    self.assertEqual(models.calls.count((DEEPSEEK, "via_english")), expected_calls)

    def test_the_backup_reads_only_after_gemini_has_used_its_retries(self):
        with fake_models({GEMINI: [status(503), status(503)]}) as models:
            self.assertEqual(contract_reading()["model_a"], GEMINI)
        self.assertEqual(models.calls.count((GEMINI, "direct_original")), 3)
        self.assertNotIn(BACKUP_CALLS[0], models.calls)
        with fake_models({GEMINI: status(503), GLM: [status(502), status(503)]}) as models:
            self.assertEqual(contract_reading()["model_b"], GLM)
        self.assertEqual(models.calls.count((GEMINI, "direct_original")), 4)
        self.assertEqual(models.calls.count((GLM, "via_english")), 3)

    def _clocked_fault(self, *, durations, limit=35.0, pauses=(1.0, 3.0), check_remaining=None):
        """Run one failing _ModelCall on a fake clock with zero real waiting."""
        now = [100.0]
        slept = []

        class ClockedFault:
            tries = 0

            def read_document(self, **_request):
                self.tries += 1
                now[0] += durations[self.tries - 1]
                raise status(503)

        def fake_sleep(seconds):
            slept.append(seconds)
            now[0] += seconds

        adapter = ClockedFault()
        token = None
        if check_remaining is not None:
            token = reading_service.check_deadline.set(now[0] + check_remaining)
        try:
            with (
                patch("api.reading_service.model_timeout_seconds", lambda: limit),
                patch("api.reading_service.RETRY_PAUSES_SECONDS", pauses),
                patch("api.reading_service.monotonic", lambda: now[0]),
                patch("api.reading_service.sleep", fake_sleep),
            ):
                call = reading_service._ModelCall(PRIMARY_READERS[1], adapter, {})
                with self.assertRaises(HTTPError):
                    call.result()
        finally:
            if token is not None:
                reading_service.check_deadline.reset(token)
        return adapter.tries, slept

    def test_the_retries_share_the_time_of_the_first_try(self):
        # All four tries fit inside the 35 s call limit.
        self.assertEqual(self._clocked_fault(durations=(5.0, 5.0, 5.0, 5.0)), (4, [1.0, 3.0, 10.0]))

        # First pause would not fit in what is left, so the first failure is returned at once.
        self.assertEqual(self._clocked_fault(durations=(34.5,)), (1, []))

        # Second try fits, but the 3 s pause before the third try does not fit in 35 s.
        self.assertEqual(self._clocked_fault(durations=(15.0, 17.0)), (2, [1.0]))

        # Exact boundary: 15 + 1 + 16 + 3 == 35 does not start a third try.
        self.assertEqual(self._clocked_fault(durations=(15.0, 16.0)), (2, [1.0]))

        # Check deadline earlier than the 35 s call limit also stops the third try.
        self.assertEqual(self._clocked_fault(durations=(10.0, 7.0), check_remaining=20.0), (2, [1.0]))

    def test_a_third_try_that_runs_past_the_limit_times_out(self):
        class SlowFault:
            tries = 0

            def read_document(self, **_request):
                self.tries += 1
                sleep(0.12)
                raise status(503)

        adapter = SlowFault()
        with (
            patch("api.reading_service.model_timeout_seconds", lambda: 0.30),
            patch("api.reading_service.RETRY_PAUSES_SECONDS", (0.01, 0.01)),
        ):
            started = monotonic()
            call = reading_service._ModelCall(PRIMARY_READERS[1], adapter, {})
            with self.assertRaises(TimeoutError):
                call.result()
            waited = monotonic() - started
        self.assertEqual(adapter.tries, 3)
        self.assertLess(waited, 1.0)

    def test_it_waits_one_then_three_seconds_before_the_retries(self):
        self.assertEqual(reading_service.RETRY_PAUSES_SECONDS, (1.0, 3.0))
        self.assertEqual(reading_service.LATE_503_PAUSE_SECONDS, 10.0)
        with fake_models({DEEPSEEK: [status(503), status(503)]}, backup=False) as models:
            paused_after = []
            with (
                patch("api.reading_service.RETRY_PAUSES_SECONDS", (1.0, 3.0)),
                patch(
                    "api.reading_service.sleep",
                    lambda seconds: paused_after.append((seconds, models.calls.count((DEEPSEEK, "via_english")))),
                ),
            ):
                contract_reading()
        self.assertEqual(paused_after, [(1.0, 1), (3.0, 2)])
        self.assertEqual(models.calls.count((DEEPSEEK, "via_english")), 3)

    def test_give_up_during_either_pause_stops_it(self):
        for stop_on_pause in (1, 2, 3):
            with self.subTest(stop_on_pause=stop_on_pause):
                class AlwaysBusy:
                    tries = 0

                    def read_document(self, **_request):
                        self.tries += 1
                        raise status(503)

                adapter = AlwaysBusy()
                pauses = []
                in_pause = Event()
                resume_pause = Event()

                def fake_sleep(seconds):
                    pauses.append(seconds)
                    if len(pauses) == stop_on_pause:
                        in_pause.set()
                        resume_pause.wait(5)

                with (
                    patch("api.reading_service.RETRY_PAUSES_SECONDS", (1.0, 3.0)),
                    patch("api.reading_service.LATE_503_PAUSE_SECONDS", 10.0),
                    patch("api.reading_service.sleep", fake_sleep),
                ):
                    call = reading_service._ModelCall(PRIMARY_READERS[1], adapter, {})
                    self.assertTrue(in_pause.wait(5))
                    call.give_up()
                    resume_pause.set()
                    with self.assertRaises(HTTPError):
                        call.result()
                self.assertEqual(adapter.tries, stop_on_pause)
                self.assertEqual(pauses, [1.0, 3.0, 10.0][:stop_on_pause])

    def test_a_call_nobody_waits_for_is_not_retried(self):
        # Gemini is turned away at once, while the other call of the pair is still in its pause.
        behaviour = {GEMINI: status(429), DEEPSEEK: [status(503)]}
        with fake_models(behaviour, backup=False) as models, patch("api.reading_service.RETRY_PAUSES_SECONDS", (0.5, 0.5)):
            with self.assertRaises(HTTPError):
                contract_reading()
            sleep(1.0)
        self.assertEqual(models.calls.count((DEEPSEEK, "via_english")), 1)

    def test_a_certificate_failure_is_not_retried(self):
        for error in (SSLCertVerificationError("invented"), URLError(SSLCertVerificationError("invented"))):
            with self.subTest(error=repr(error)), fake_models({DEEPSEEK: [error]}, backup=False) as models:
                with self.assertRaises(type(error)):
                    contract_reading()
                self.assertEqual(models.calls.count((DEEPSEEK, "via_english")), 1)

    def test_no_call_and_no_retry_once_the_check_has_expired(self):
        token = reading_service.check_deadline.set(monotonic() - 1)
        try:
            with fake_models({DEEPSEEK: [status(503)]}, backup=False) as models:
                with self.assertRaises(TimeoutError):
                    contract_reading()
        finally:
            reading_service.check_deadline.reset(token)
        self.assertEqual(models.calls, [])

    def test_a_call_still_running_when_the_check_ends_is_not_waited_for(self):
        token = reading_service.check_deadline.set(monotonic() + 0.3)
        started = monotonic()
        try:
            with fake_models({GEMINI: "hang", DEEPSEEK: "hang"}, backup=False), self.assertRaises(TimeoutError):
                contract_reading()
        finally:
            reading_service.check_deadline.reset(token)
        self.assertLess(monotonic() - started, 3)  # the call's own limit here is 5 s

    def test_a_request_is_given_only_the_time_the_check_has_left(self):
        class Slow:
            timeout_s = 45

            def read_document(self, **_request):
                return {}

        for left, most in ((3.0, 3.0), (600.0, 45)):
            adapter = Slow()
            token = reading_service.check_deadline.set(monotonic() + left)
            try:
                reading_service._ModelCall(PRIMARY_READERS[1], adapter, {}).result()
            finally:
                reading_service.check_deadline.reset(token)
            self.assertLessEqual(adapter.timeout_s, most)
            self.assertGreater(adapter.timeout_s, most - 1)

    def test_the_default_daily_cap_stays_at_125_while_worst_case_fits_62(self):
        # The first try, the two retries and the later one after a quick 503.
        calls_per_check, max_tries = 2, 2 + len(reading_service.RETRY_PAUSES_SECONDS)
        self.assertEqual(DEFAULT_DAILY_LIVE_CHECKS, 125)
        self.assertEqual(500 // (calls_per_check * max_tries), 62)

    def test_a_third_try_ending_at_36_seconds_answers_with_backup_off(self):
        now = [100.0]
        durations = [1.5, 1.2, 29.3]  # 1.5 + 1.0 + 1.2 + 3.0 + 29.3 = 36.0 s

        class SlowThirdSuccess:
            tries = 0

            def read_document(self, **_request):
                self.tries += 1
                now[0] += durations[self.tries - 1]
                if self.tries < 3:
                    raise status(503)
                return {"ok": True}

        def fake_sleep(seconds):
            now[0] += seconds

        adapter = SlowThirdSuccess()
        with (
            patch.dict(os.environ, {BACKUP_ENV: ""}),
            patch("api.reading_service.RETRY_PAUSES_SECONDS", (1.0, 3.0)),
            patch("api.reading_service.monotonic", lambda: now[0]),
            patch("api.reading_service.sleep", fake_sleep),
        ):
            call = reading_service._ModelCall(PRIMARY_READERS[1], adapter, {})
            result = call.result()
        self.assertEqual(result, {"ok": True})
        self.assertEqual(adapter.tries, 3)
        self.assertAlmostEqual(now[0] - 100.0, 36.0)
        self.assertLess(now[0], call._deadline)

    def test_a_call_past_45_seconds_times_out_with_backup_off(self):
        now = [100.0]
        started = Event()
        release = Event()

        class Hung:
            def read_document(self, **_request):
                started.set()
                release.wait(5)

        try:
            with (
                patch.dict(os.environ, {BACKUP_ENV: ""}),
                patch("api.reading_service.monotonic", lambda: now[0]),
            ):
                call = reading_service._ModelCall(PRIMARY_READERS[1], Hung(), {})
                self.assertEqual(call._deadline, 145.0)
                self.assertTrue(started.wait(5))
                now[0] = 145.1
                with self.assertRaises(TimeoutError):
                    call.result()
        finally:
            release.set()


def ask(server, parts):
    """One check, waiting longer for the reply than the shared helper does."""
    outgoing = Request(
        f"http://127.0.0.1:{server.server_port}/api/checks", data=multipart(parts),
        headers={"Content-Type": MULTIPART, "Origin": DEFAULT_ORIGIN}, method="POST",
    )
    try:
        response = urlopen(outgoing, timeout=60)  # longer than any scaled check
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.loads(response.read())


class CheckTimeTests(unittest.TestCase):
    """Worst case: each document fails its first call at the limit, then needs the backup."""

    def test_the_sum_of_the_real_limits_fits_one_check(self):
        documents, pairs_per_document = 2, 2
        with patch.dict(os.environ, {BACKUP_ENV: ""}):
            self.assertEqual(reading_service.model_timeout_seconds(), 45)
            self.assertLessEqual(documents * reading_service.model_timeout_seconds(), CHECK_TIMEOUT_SECONDS)
        with patch.dict(os.environ, {BACKUP_ENV: "1"}):
            self.assertEqual(reading_service.model_timeout_seconds(), 35)
            self.assertLessEqual(
                documents * pairs_per_document * reading_service.model_timeout_seconds(), CHECK_TIMEOUT_SECONDS,
            )

    def test_adapters_and_cache_key_use_the_active_timeout(self):
        for backup_value, expected in (("", 45), ("1", 35)):
            with self.subTest(backup=backup_value), patch.dict(os.environ, {BACKUP_ENV: backup_value}):
                self.assertEqual(reading_service.model_timeout_seconds(), expected)
                self.assertEqual(_live_model_key(), _live_model_key(timeout_seconds=expected))
                with (
                    patch("reader.adapters.GeminiVisionAdapter") as gemini,
                    patch("reader.adapters.OpenAICompatibleVisionAdapter") as adaption,
                ):
                    reading_service._adapter(PRIMARY_READERS[0])
                    reading_service._adapter(PRIMARY_READERS[1])
                self.assertEqual(gemini.call_args.kwargs["timeout_s"], expected)
                self.assertEqual(adaption.call_args.kwargs["timeout_s"], expected)

    def check(self, behaviour: dict, *, scale: float, backup: bool = True):
        parts = [("promise_text", b"Invented promise"), ("contract_file", image(size=(1200, 900)))]
        base = reading_service.BACKUP_MODEL_TIMEOUT_SECONDS if backup else MODEL_TIMEOUT_SECONDS
        limit = scale * base
        with fake_models(behaviour, timeout=limit, backup=backup), redirect_stderr(io.StringIO()):
            with running(configured_readers(fake=False), check_timeout=scale * CHECK_TIMEOUT_SECONDS) as server:
                return ask(server, parts)

    def test_slow_models_in_the_worst_case_still_answer_in_time(self):
        scale = 3 / 35  # one model limit is three seconds, the whole check 12.4
        # Both backup calls take 1.8 s: together 9.6 s in all, in turn 13.2 s and too late.
        # The 2.8 s left over is for a slow test machine.
        behaviour = {GEMINI: "hang", (DEEPSEEK, "direct_original"): 1.8, (GLM, "via_english"): 1.8}
        code, body = self.check(behaviour, scale=scale)
        self.assertEqual(code, 200)
        self.assertEqual(len(body["facts"]), len(FACT_NAMES))

    def test_no_valid_pair_returns_the_existing_errors(self):
        for backup, expected in ((status(503), (502, "reader_failed")), ("hang", (504, "timeout"))):
            with self.subTest(expected=expected):
                scale = (1 if backup == "hang" else 10) / 35
                code, body = self.check({GEMINI: status(503), GLM: backup}, scale=scale)
                self.assertEqual((code, body), (expected[0], {"error": expected[1]}))

    def test_a_dropped_model_connection_still_gets_a_reply(self):
        for dropped in (ConnectionResetError(), BrokenPipeError()):
            for model, backup in ((GEMINI, False), (DEEPSEEK, False), (GLM, True)):
                behaviour = {model: dropped}
                if model == GLM:
                    behaviour[GEMINI] = status(503)
                with self.subTest(dropped=repr(dropped), model=model):
                    code, body = self.check(behaviour, scale=10 / 35, backup=backup)
                    self.assertEqual((code, body), (502, {"error": "reader_failed"}))

    def test_with_the_setting_off_the_service_returns_the_existing_errors(self):
        for gemini, expected in ((status(503), (502, "reader_failed")), ("hang", (504, "timeout"))):
            with self.subTest(expected=expected):
                scale = (1 if gemini == "hang" else 10) / 35
                code, body = self.check({GEMINI: gemini}, scale=scale, backup=False)
                self.assertEqual((code, body), (expected[0], {"error": expected[1]}))


class SmokeRunTests(unittest.TestCase):
    def test_forcing_gemini_off_leaves_nothing_behind(self):
        adapter = reading_service._adapter
        for before in ({}, {BACKUP_ENV: "0"}):
            with self.subTest(before=before), patch.dict(os.environ, before, clear=True):
                with self.assertRaises(KeyError), live_smoke.gemini_off():
                    self.assertTrue(reading_service.backup_enabled())
                    raise KeyError("the run failed")
                self.assertEqual(dict(os.environ), before)
                self.assertIs(reading_service._adapter, adapter)

    def test_gemini_forced_off_reads_with_the_backup_and_restores_the_setting(self):
        output = io.StringIO()
        with fake_models(backup=False) as models, redirect_stdout(output), redirect_stderr(io.StringIO()):
            with live_smoke.gemini_off(), live_smoke.own_service() as (port, calls):
                live_smoke.run(port, calls, (1,))
            self.assertEqual(os.environ[BACKUP_ENV], "")
        self.assertIn(f"call {GLM}", output.getvalue())
        self.assertIn(f"call {GEMINI} 0.0s HTTPError", output.getvalue())
        self.assertNotIn((GEMINI, "direct_original"), models.calls)

    def test_reports_models_truth_and_credits(self):
        output = io.StringIO()
        with fake_models(), redirect_stdout(output):
            with live_smoke.own_service() as (port, calls):
                live_smoke.run(port, calls, (1,))
        text = output.getvalue()
        self.assertIn(f"call {GEMINI}", text)
        self.assertIn(f"call {DEEPSEEK}", text)
        # Two DeepSeek calls of a million input tokens each at 0.30.
        self.assertIn("Credits in this run (estimated from tokens): 0.6000", text)
        self.assertIn("contract WRONG: 'not_stated' (truth 8)", text)
        self.assertIsNone(reading_service.model_call_observer)

    def test_an_intended_retake_is_reported_and_the_run_goes_on(self):
        output = io.StringIO()
        with fake_models() as models, redirect_stdout(output):
            with live_smoke.own_service() as (port, calls):
                live_smoke.run(port, calls, (3, 1))
        text = output.getvalue()
        self.assertIn("needs_retake (contract glare_detected)", text)
        self.assertIn("as intended", text)
        self.assertNotIn("NOT AS INTENDED", text)
        self.assertIn("Pair 01", text)
        self.assertEqual(len(models.calls), 4)  # both documents of pair 1, nothing for pair 3

    def test_only_a_contract_retake_of_a_retake_fixture_is_intended(self):
        self.assertEqual([live_smoke.expects_retake(index) for index in live_smoke.PAIRS], [False, True, False])

        def intended(index=3, status=422, error="needs_retake", documents=("contract",)):
            issues = [{"document": document, "code": "glare_detected"} for document in documents]
            return live_smoke.intended_retake(index, status, {"error": error, "issues": issues})

        self.assertTrue(intended())
        for wrong in (
            {"index": 1}, {"status": 500}, {"error": "reader_failed"}, {"documents": ()},
            {"documents": ("promise",)}, {"documents": ("promise", "contract")},
        ):
            with self.subTest(wrong=wrong):
                self.assertFalse(intended(**wrong))

    def test_an_unintended_retake_stops_the_run(self):
        output = io.StringIO()
        with fake_models(), redirect_stdout(output), patch("api.live_smoke.expects_retake", lambda _: False):
            with live_smoke.own_service() as (port, calls), self.assertRaises(SystemExit) as stopped:
                live_smoke.run(port, calls, (3, 1))
        self.assertEqual(stopped.exception.code, 1)
        self.assertNotIn("Pair 01", output.getvalue())

    def test_a_retake_fixture_that_gets_read_fails_the_run(self):
        output = io.StringIO()
        with fake_models(), redirect_stdout(output), patch("api.live_smoke.expects_retake", lambda _: True):
            with live_smoke.own_service() as (port, calls), self.assertRaises(SystemExit) as stopped:
                live_smoke.run(port, calls, (1,))
        self.assertIn("pairs [1]", str(stopped.exception.code))
        self.assertIn("NOT AS INTENDED", output.getvalue())

    def test_a_worked_out_total_is_checked_as_a_sum_and_not_counted(self):
        real = check_server.check_readings

        def with_worked_out_total(*args, **kwargs):
            result = real(*args, **kwargs)
            row = next(row for row in result["facts"] if row["fact"] == "total_pay")
            row["promise"] = {"status": "read", "value": 1500.0, "unit": "SAR/month", "worked_out": True}
            return result

        output = io.StringIO()
        with fake_models(), redirect_stdout(output), patch("api.check_server.check_readings", with_worked_out_total):
            with live_smoke.own_service() as (port, calls):
                live_smoke.run(port, calls, (1,))
        text = output.getvalue()
        self.assertIn("promise: worked out by code, below", text)
        self.assertIn(
            "total_pay worked out (promise): 1500.0 SAR/month | adds up: basic pay plus stated cash "
            "allowances is 1500 SAR/month",
            text,
        )
        counts = re.search(r"Readings: (\d+) right, (\d+) cannot verify, (\d+) WRONG", text)
        self.assertEqual(sum(map(int, counts.groups())), 2 * len(FACT_NAMES) - 1)

    def test_a_worked_out_total_must_be_basic_pay_plus_stated_cash_allowances(self):
        def check(total, allowances, unit="SAR/month", basic=1200, status="read"):
            document = {
                "basic_pay": {"status": "read", "value": basic, "unit": "SAR/month"},
                "allowances": {"status": status, "value": allowances, "unit": unit},
            }
            return live_smoke.check_sum({"value": total, "unit": "SAR/month"}, document).split(":")[0]

        self.assertEqual(check(1600.0, 400), "adds up")
        self.assertEqual(check(1500.0, 400), "DOES NOT ADD UP")
        self.assertEqual(check(1200.0, "free housing", unit=None), "adds up")
        self.assertEqual(check(1600.0, "free housing", unit=None), "DOES NOT ADD UP")
        self.assertEqual(check(1200.0, 0, unit=None), "adds up")
        self.assertEqual(check(3.3, 2.2, basic=1.1), "adds up")
        self.assertEqual(check(1400.0, 200, unit="USD/month"), "cannot be checked")
        self.assertEqual(check(1200.0, "200 housing + 100 food"), "cannot be checked")
        self.assertEqual(check(1200.0, None, unit=None, status="not_stated"), "cannot be checked")
        self.assertEqual(check(1.0, 0, basic=True), "cannot be checked")

    def test_judge_counts_only_a_confident_false_answer_as_wrong(self):
        truth = {"status": "read", "value": "AC Technician", "unit": None}
        self.assertEqual(live_smoke.judge({"status": "read", "value": "ac_technician", "unit": None}, truth), "right")
        self.assertEqual(live_smoke.judge({"status": "cannot_verify"}, truth), "cannot_verify")
        self.assertEqual(live_smoke.judge({"status": "not_stated"}, truth), "WRONG")
        flag = {"status": "read", "value": True, "unit": None}
        self.assertEqual(live_smoke.judge({"status": "read", "value": 1, "unit": None}, flag), "WRONG")
        money = {"status": "read", "value": 1200, "unit": "SAR/month"}
        self.assertEqual(live_smoke.judge({"status": "read", "value": 1200.0, "unit": "SAR/month"}, money), "right")
        self.assertEqual(live_smoke.judge({"status": "read", "value": 1200, "unit": "QAR/month"}, money), "WRONG")

    def test_smoke_run_joins_lingering_model_threads_with_the_active_timeout(self):
        for backup_value, expected in (("", 45), ("1", 35)):
            joined = []

            class FakeThread:
                name = reading_service.MODEL_CALL_THREAD

                def join(self, timeout=None):
                    joined.append(timeout)

            with (
                self.subTest(backup=backup_value),
                patch.dict(os.environ, {BACKUP_ENV: backup_value}),
                patch("api.reading_service._adapter", Models().adapter),
                patch("api.reading_service.RETRY_PAUSES_SECONDS", (0.01, 0.01)),
                patch("api.live_smoke.threads", lambda: [FakeThread()]),
                redirect_stdout(io.StringIO()),
            ):
                with live_smoke.own_service() as (port, calls):
                    live_smoke.run(port, calls, (1,))
            self.assertEqual(joined, [expected])


if __name__ == "__main__":
    unittest.main()
