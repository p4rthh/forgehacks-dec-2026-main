"""One command that tries the whole product on invented data (#83).

    python -m api.product_test          # the bad days only, faked: nothing is sent, no keys needed
    python -m api.product_test --live   # the real services too: this spends credits

Everything goes over HTTP to the service, started here on a loopback port the way
``check_server.main`` starts it. Every request the service sends out passes one
meter, which counts it and enforces the credit limit, or fakes a bad day. The
report holds verdicts and codes only: no document text, model text or key.
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.client import HTTPConnection
import io
import json
import os
import re
import socket
from threading import Condition, Thread
from time import monotonic
from typing import Callable, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
import urllib.request
from urllib.response import addinfourl
from uuid import uuid4

from agent.config import CREDITS_PER_MILLION
from api import reading_service
from api.case_brief import CASE_BRIEF_PATH, briefs_from_env
from api.check_server import DEFAULT_ORIGIN, HEALTH_PATH, MESSAGE_CHECK_PATH, PATH, CheckServer
from api.formats import FACT_NAMES
from api.job_market import JOB_MARKET_PATH
from api.live_smoke import check_sum, fixture_inputs, judge, multipart, truth
from case_agent import samples
from reader.env import get_backend_api_key

# Hard limits of one run. Adaption credits are estimated from token counts; Gemini's free tier and
# Kariaa are not priced, so the number of calls is limited too.
MAX_CREDITS = 3.0
MAX_CALLS = 120
# Charged for an Adaption call whose cost cannot be known, and held back while a call is in flight.
ASSUMED_CREDITS = 0.05

# Seconds after which a step that passed is reported as slow. The web app gives up at 180.
SLOW = {"health": 2.0, "check": 60.0, "message": 60.0, "jobs": 30.0, "brief": 60.0}
# A typed offer and a screenshot of one, both invented (testset/promises).
PAIRS = ((1, "typed offer"), (5, "photo of an offer"))
CASE_ID = 101
JOB = {"job_title": "electrician", "country": "SA", "monthly_pay": 1800, "currency": "SAR", "consent": True}
# Invented. A worker's message with two warning signs, and one with none.
MESSAGE = (
    "Pay a visa fee of 65,000 rupees to us before you travel.\n"
    "We will keep your passport with us until your contract ends."
)
CLEAN_MESSAGE = "Please come to our office on Monday morning to meet the manager."
PASSPORT_CODES = {"original_passport_demand", "passport_line_to_check", "retention_of_identity_documents"}
FEE_CODES = {"upfront_fee_demand", "fee_line_to_check", "debt_bondage"}
NO_SIGNS = {"no_signs_found", "no_signs_in_translation"}
# Error codes the web app has its own sentence for (api/README.md).
CLEAR_CODES = {"reader_failed", "reader_not_connected", "service_busy", "timeout", "rate_limited",
               "daily_limit_reached"}
FAKE_SETTINGS = ("SAMEDEAL_FAKE_READERS", "SAMEDEAL_FAKE_SCAM_CHECK", "SAMEDEAL_FAKE_JOB_MARKET")
# Switched off for every run: fixture mode, the backup readers and a hosted source list would change what is tried.
SETTINGS_OFF = (*FAKE_SETTINGS, "SAMEDEAL_BACKUP_READERS", "SAMEDEAL_SOURCES_DATASET_ID")
KEYS = ("GEMINI_API_KEY", "ADAPTION_API_KEY")
MAX_REPLY_BYTES = 5_000_000

BY_HAND = """Saved cases are not tested here: they need a Momen login. By hand, with invented data only:
  1. Sign up as a new worker.
  2. Run a check of an invented pair and save it. Open it again: the terms and warnings match the result.
  3. Share it with the support group, with an invented recruiter name.
  4. Sign in as the support account: the case is there, and nothing of an unshared case is.
  5. As the worker, stop sharing. As support, the case is gone.
  6. Delete the case. It is gone for the worker."""


class LimitReached(URLError):
    """The meter refused to send a request. The service treats it as a failed connection."""


@dataclass
class Call:
    service: str
    model: str
    outcome: str = "no reply"
    credits: float = 0.0


def _service_of(url: str) -> str:
    host = urlsplit(url).hostname or ""
    for name, part in (("gemini", "googleapis.com"), ("adaption", "adaptionlabs.ai"), ("kariaa", "kariaa.com")):
        if host == part or host.endswith("." + part):
            return name
    return "other"


def _model_of(url: str, data: object) -> str:
    named = re.search(r"/models/([A-Za-z0-9._-]+):", url)
    if named:
        return named.group(1)
    try:
        model = json.loads(data)["model"]
    except (TypeError, ValueError, KeyError):
        return "-"
    return model if isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9._/-]{1,60}", model) else "-"


def _price(call: Call, body: bytes) -> float:
    """Adaption credits of one reply. Only Adaption is priced."""
    if call.service != "adaption":
        return 0.0
    try:
        usage = json.loads(body)["usage"]
        price = CREDITS_PER_MILLION[call.model]
        return (usage["prompt_tokens"] * price[0] + usage["completion_tokens"] * price[1]) / 1e6
    except (ValueError, KeyError, TypeError):
        return ASSUMED_CREDITS


class Meter:
    """Stands where every outgoing request passes. With ``fault`` set, nothing is sent."""

    def __init__(
        self, fault: Callable[[str, urllib.request.Request], object] | None = None,
        *, max_credits: float = MAX_CREDITS, max_calls: int = MAX_CALLS,
    ) -> None:
        self.fault = fault
        self.max_credits = max_credits
        self.max_calls = max_calls
        self.calls: list[Call] = []
        self.stopped = False
        self._in_flight = 0
        self._changed = Condition()

    @property
    def credits(self) -> float:
        return sum(call.credits for call in self.calls)

    def settle(self, seconds: float = 60.0) -> None:
        """Wait for requests the service gave up on: they still spend."""
        with self._changed:
            self._changed.wait_for(lambda: self._in_flight == 0, seconds)

    def _start(self, call: Call) -> None:
        with self._changed:
            held = self._in_flight * ASSUMED_CREDITS + (ASSUMED_CREDITS if call.service == "adaption" else 0)
            # Once stopped, nothing more goes out, whoever asks and however cheap it would be.
            if self.fault is None and (
                self.stopped or len(self.calls) >= self.max_calls or self.credits + held > self.max_credits
            ):
                self.stopped = True
                raise LimitReached("the limit of this run is reached")
            self.calls.append(call)
            self._in_flight += 1

    def _finish(self) -> None:
        with self._changed:
            self._in_flight -= 1
            self._changed.notify_all()

    def send(self, request: urllib.request.Request, really: Callable[[], object]) -> object:
        call = Call(_service_of(request.full_url), _model_of(request.full_url, request.data))
        self._start(call)
        try:
            if self.fault is not None:
                reply = self.fault(call.service, request)
                call.outcome = "faked"
                return reply
            response = really()
            with response:
                body = response.read(MAX_REPLY_BYTES)
                call.outcome, call.credits = "ok", _price(call, body)
                return addinfourl(io.BytesIO(body), response.headers, response.geturl(), response.status)
        except HTTPError as error:  # refused: nothing was generated
            call.outcome = f"HTTP {error.code}"
            raise
        except Exception as error:  # it may have been billed
            call.outcome = type(error).__name__
            if self.fault is None and call.service == "adaption":
                call.credits = ASSUMED_CREDITS
            raise
        finally:
            self._finish()

    @contextmanager
    def installed(self) -> Iterator["Meter"]:
        """Every ``urllib`` request goes through here. The service sends no other kind."""
        original = urllib.request.OpenerDirector.open
        meter = self

        def open_(director, fullurl, data=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT):
            request = fullurl if isinstance(fullurl, urllib.request.Request) else urllib.request.Request(fullurl)
            if data is not None:
                request.data = data
            return meter.send(request, lambda: original(director, fullurl, data, timeout))

        urllib.request.OpenerDirector.open = open_
        try:
            yield self
        finally:
            urllib.request.OpenerDirector.open = original


@contextmanager
def environment(changes: dict[str, str | None]) -> Iterator[None]:
    before = {name: os.environ.get(name) for name in changes}

    def apply(values: dict[str, str | None]) -> None:
        for name, value in values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    apply(changes)
    try:
        yield
    finally:
        apply(before)


@contextmanager
def service(*, agent: bool = False) -> Iterator[int]:
    """The live service on a free loopback port."""
    readers = reading_service.configured_readers(fake=False, agent=agent)
    with CheckServer(
        ("127.0.0.1", 0), readers, frozenset({DEFAULT_ORIGIN}), briefs=briefs_from_env(os.environ),
    ) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def ask(port: int, path: str, body: bytes | None = None, content_type: str = "") -> tuple[int, dict]:
    connection = HTTPConnection("127.0.0.1", port, timeout=175)
    try:
        headers = {"Origin": DEFAULT_ORIGIN}
        if content_type:
            headers["Content-Type"] = content_type
        connection.request("GET" if body is None else "POST", path, body, headers)
        response = connection.getresponse()
        try:
            payload = json.load(response)
        except ValueError:
            payload = {}
        return response.status, payload if isinstance(payload, dict) else {}
    finally:
        connection.close()


def word(value: object) -> str:
    """A code from a reply, printed only if it looks like one."""
    return value if isinstance(value, str) and re.fullmatch(r"[a-z0-9_]{1,40}", value) else "unexpected"


@dataclass
class Outcome:
    ok: bool
    detail: str
    wrong: list[str] = field(default_factory=list)


@dataclass
class Result:
    name: str
    verdict: str  # PASS, SLOW, FAIL or NOT RUN
    detail: str
    seconds: float = 0.0
    model_calls: int = 0
    kariaa_calls: int = 0
    credits: float = 0.0
    wrong: list[str] = field(default_factory=list)


def run_step(meter: Meter, name: str, slow: float, step: Callable[[], Outcome]) -> Result:
    if meter.stopped:
        return Result(name, "NOT RUN", "the limit of this run was reached")
    print(f"running: {name}", flush=True)
    mark, started = len(meter.calls), monotonic()
    try:
        outcome = step()
    except Exception as error:  # the message of an error can quote a document
        outcome = Outcome(False, f"the step broke: {type(error).__name__}")
    seconds = monotonic() - started
    meter.settle()
    calls = meter.calls[mark:]
    detail = outcome.detail
    failed = Counter(f"{call.service} {call.model} {call.outcome}" for call in calls
                     if call.outcome not in ("ok", "faked"))
    if failed:
        detail += "; failed calls: " + ", ".join(f"{what} x{count}" for what, count in failed.items())
    if meter.stopped:
        detail += "; the limit was reached during this step"
    verdict = "FAIL" if not outcome.ok or outcome.wrong or meter.stopped else "SLOW" if seconds > slow else "PASS"
    kariaa = sum(call.service == "kariaa" for call in calls)
    spent = sum(call.credits for call in calls)
    return Result(name, verdict, detail, seconds, len(calls) - kariaa, kariaa, spent, outcome.wrong)


def health(port: int) -> Outcome:
    status, payload = ask(port, HEALTH_PATH)
    return Outcome(status == 200 and payload == {"status": "ok"}, f"HTTP {status}")


def judge_check(pair: int, payload: dict, label: str) -> Outcome:
    """Every value shown against what the two invented documents really say."""
    facts = {item["fact"]: item for item in payload.get("facts", [])}
    if set(facts) != set(FACT_NAMES):
        return Outcome(False, "the reply does not hold the eleven terms")
    promise, contract = truth(pair)
    seen: Counter = Counter()
    wrong = []
    for name in FACT_NAMES:
        for side, document in (("promise", promise), ("contract", contract)):
            read = facts[name][side]
            if name == "total_pay" and read["status"] == "read" and read.get("worked_out"):
                answer = check_sum(read, document)
                if answer.startswith("DOES NOT"):
                    wrong.append(f"{label}: {name}, {side}: a total worked out by code does not add up")
                # Its parts cannot settle it, so only a total the document states itself can bear it out.
                elif answer.startswith("cannot be checked") and judge(read, document[name]) != "right":
                    wrong.append(f"{label}: {name}, {side}: a total worked out by code that nothing in the "
                                 "document bears out")
                continue
            verdict = judge(read, document[name])
            seen[verdict] += 1
            if verdict == "WRONG":
                wrong.append(f"{label}: {name}, {side}: shown with confidence and not what the document says")
    detail = f"{seen['right']} right, {seen['cannot_verify']} cannot verify, {seen['WRONG']} WRONG"
    return Outcome(seen["right"] > 0, detail, wrong)


def contract_check(port: int, pair: int, label: str) -> Outcome:
    media_type, body = multipart(fixture_inputs(pair))
    status, payload = ask(port, PATH, body, media_type)
    if status != 200:
        return Outcome(False, f"HTTP {status} {word(payload.get('error'))}")
    if payload.get("invented"):
        return Outcome(False, "the service is in fixture mode: nothing was read")
    return judge_check(pair, payload, label)


def form(fields: dict[str, bytes]) -> tuple[str, bytes]:
    boundary = "samedeal-" + uuid4().hex
    parts = []
    for name, contents in fields.items():
        head = f'Content-Disposition: form-data; name="{name}"'
        if name.endswith("_file"):
            head += '; filename="invented.png"'
        parts.extend([f"--{boundary}\r\n{head}\r\n\r\n".encode(), contents, b"\r\n"])
    parts.append(f"--{boundary}--\r\n".encode())
    return f"multipart/form-data; boundary={boundary}", b"".join(parts)


def picture_of(text: str) -> bytes:
    """A large, plain picture of an invented message."""
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1600, 900), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=40)
    for number, line in enumerate(text.replace(". ", ".\n").splitlines()):
        draw.text((60, 80 + 70 * number), line, fill="black", font=font)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def message_check(port: int, fields: dict[str, bytes]) -> tuple[int, dict]:
    media_type, body = form({**fields, "consent": b"true"})
    return ask(port, MESSAGE_CHECK_PATH, body, media_type)


def message_signs(port: int, fields: dict[str, bytes], label: str) -> Outcome:
    status, payload = message_check(port, fields)
    if status != 200:
        return Outcome(False, f"HTTP {status} {word(payload.get('error'))}")
    state = word(payload.get("state"))
    codes = {warning.get("code") for warning in payload.get("warnings", [])}
    checked = {name: word(payload.get(name)) for name in ("model_status", "kariaa_status")}
    detail = (f"{state}; passport sign {'found' if codes & PASSPORT_CODES else 'MISSED'}, fee sign "
              f"{'found' if codes & FEE_CODES else 'MISSED'}; model {checked['model_status']}, "
              f"Kariaa {checked['kariaa_status']}")
    wrong = [f"{label}: says no signs for a message that asks for a fee and the passport"] if state in NO_SIGNS else []
    ok = (state == "signs_found" and bool(codes & PASSPORT_CODES) and bool(codes & FEE_CODES)
          and set(checked.values()) == {"checked"})
    return Outcome(ok, detail, wrong)


def job_lookup(port: int) -> tuple[int, dict]:
    return ask(port, JOB_MARKET_PATH, json.dumps(JOB).encode(), "application/json")


def similar_jobs(port: int) -> Outcome:
    status, payload = job_lookup(port)
    if status != 200:
        return Outcome(False, f"HTTP {status} {word(payload.get('error'))}")
    pay, jobs = payload.get("pay") or {}, payload.get("jobs") or {}
    detail = (f"pay {word(pay.get('status'))}, jobs {word(jobs.get('status'))} "
              f"({len(jobs.get('items') or [])} found; there is no known truth to compare with)")
    ok = (payload.get("sent_to_kariaa") is not None
          and "could_not_check" not in (pay.get("status"), jobs.get("status")))
    return Outcome(ok, detail)


def case_brief(port: int, *, model_expected: bool) -> Outcome:
    case = samples.cases()[CASE_ID]
    status, payload = ask(port, CASE_BRIEF_PATH, json.dumps({"case": case}).encode(), "application/json")
    if status != 200:
        return Outcome(False, f"HTTP {status} {word(payload.get('error'))}")
    changed = {f"fact:{row['fact']}" for row in case["facts"] if row["status"] == "changed"}
    lines = (payload.get("sections") or {}).get("key_changes") or []
    missing = changed - {item for line in lines for item in line.get("ids", [])}
    outcome = word((payload.get("run") or {}).get("outcome"))
    detail = f"{word(payload.get('status'))}, {len(changed) - len(missing)} of {len(changed)} changes named, run {outcome}"
    wrong = [f"case brief: leaves out {len(missing)} changed term(s)"] if missing else []
    signs = {f"fact:{sign['fact']}" for sign in case["warnings"]}
    named = {item for line in (payload.get("sections") or {}).get("warning_signs") or []
             for item in line.get("ids", []) if item.startswith("fact:")}
    if signs - named:
        wrong.append(f"case brief: leaves out the warning sign on {len(signs - named)} term(s)")
    if named - signs:
        wrong.append(f"case brief: shows a warning sign on {len(named - signs)} term(s) that have none")
    if payload.get("invented") is not True:
        wrong.append("case brief: an invented case is not marked as invented")
    detail += f", {len(signs & named)} of {len(signs)} warning signs shown"
    ok = payload.get("status") == "draft" and (not model_expected or outcome == "finished")
    return Outcome(ok, detail, wrong)


def run_live(meter: Meter) -> list[Result]:
    """The product against the real services. ``meter`` must be installed."""
    results = []
    with environment(dict.fromkeys(SETTINGS_OFF)):
        with service() as port:
            results.append(run_step(meter, "health", SLOW["health"], lambda: health(port)))
            for agent in (False, True):
                state = "agent on" if agent else "agent off"
                with service(agent=agent) as check_port:
                    for pair, kind in PAIRS:
                        name = f"contract check, {kind}, {state}"
                        results.append(run_step(
                            meter, name, SLOW["check"], lambda: contract_check(check_port, pair, name)))
            messages = (
                ("message check, typed", {"message_text": MESSAGE.encode()}),
                ("message check, picture", {"message_file": picture_of(MESSAGE)}),
            )
            for name, fields in messages:
                results.append(run_step(meter, name, SLOW["message"], lambda: message_signs(port, fields, name)))
            results.append(run_step(meter, "similar jobs", SLOW["jobs"], lambda: similar_jobs(port)))
            results.append(run_step(meter, "case brief", SLOW["brief"], lambda: case_brief(port, model_expected=True)))
    return results


def _cut_off(service_name: str) -> bytes:
    """A reply that stopped partway, in the shape each provider uses."""
    if service_name == "gemini":
        reply = {"candidates": [{"content": {"parts": [{"text": '{"facts": ['}]}, "finishReason": "MAX_TOKENS"}]}
    else:
        reply = {"choices": [{"message": {"content": '{"signs": ['}, "finish_reason": "length"}]}
    return json.dumps(reply).encode()


def _reply(request: urllib.request.Request, body: bytes) -> addinfourl:
    return addinfourl(io.BytesIO(body), {}, request.full_url, 200)


def _models_fail(how: str) -> Callable[[str, urllib.request.Request], object]:
    """Every model call meets the same trouble. Kariaa cannot be reached either."""
    def fault(service_name: str, request: urllib.request.Request) -> object:
        if service_name == "kariaa":
            raise URLError("faked: not reachable")
        if how == "timeout":
            raise TimeoutError("faked")
        if how == "cut off":
            return _reply(request, _cut_off(service_name))
        raise HTTPError(request.full_url, int(how), "faked", {}, None)

    return fault


def _kariaa_down(service_name: str, request: urllib.request.Request) -> object:
    """The model answers that it sees no sign; Kariaa cannot be reached."""
    if service_name == "kariaa":
        raise URLError("faked: not reachable")
    answer = {"choices": [{"message": {"content": '{"signs": []}'}, "finish_reason": "stop"}]}
    return _reply(request, json.dumps(answer).encode())


def clear_error(port: int) -> Outcome:
    media_type, body = multipart(fixture_inputs(PAIRS[0][0]))
    status, payload = ask(port, PATH, body, media_type)
    code = word(payload.get("error"))
    return Outcome(status != 200 and code in CLEAR_CODES, f"the worker is told: HTTP {status} {code}")


def never_all_clear(port: int, text: str, label: str, *, has_signs: bool) -> Outcome:
    """With a checker down the answer is "could not check", with whatever code alone found."""
    status, payload = message_check(port, {"message_text": text.encode()})
    state = word(payload.get("state")) if status == 200 else word(payload.get("error"))
    codes = {warning.get("code") for warning in payload.get("warnings", [])}
    wrong = [f"{label}: says no signs although the checks could not run"] if state in NO_SIGNS else []
    ok = state == "could_not_check"
    detail = f"the worker is told: {state}"
    if has_signs:
        listed = bool(codes & PASSPORT_CODES) and bool(codes & FEE_CODES)
        ok = state in ("signs_found", "could_not_check") and listed
        detail += f", with the fee and passport signs {'listed' if listed else 'MISSING'}"
    return Outcome(ok, detail, wrong)


def jobs_unchecked(port: int) -> Outcome:
    status, payload = job_lookup(port)
    pay, jobs = payload.get("pay") or {}, payload.get("jobs") or {}
    states = (word(pay.get("status")), word(jobs.get("status")))
    return Outcome(status == 200 and states == ("could_not_check", "could_not_check"),
                   f"the worker is told: pay {states[0]}, jobs {states[1]}")


def run_bad_days() -> list[Result]:
    """Faked trouble. Nothing is sent, and the keys in use are invented."""
    days = (
        ("busy model (429)", _models_fail("429")),
        ("busy model (503)", _models_fail("503")),
        ("model timeout", _models_fail("timeout")),
        ("cut-off reply", _models_fail("cut off")),
        ("Kariaa down", _kariaa_down),
    )
    settings = dict.fromkeys(SETTINGS_OFF)
    results = []
    with environment({**settings, **dict.fromkeys(KEYS, "invented-for-a-faked-day")}):
        for day, fault in days:
            meter = Meter(fault)
            with meter.installed(), service() as port:
                messages = [
                    ("message with signs", lambda: never_all_clear(
                        port, MESSAGE, f"{day}, message with signs", has_signs=True)),
                    ("message without signs", lambda: never_all_clear(
                        port, CLEAN_MESSAGE, f"{day}, message without signs", has_signs=False)),
                ]
                if fault is _kariaa_down:
                    steps = [*messages, ("similar jobs", lambda: jobs_unchecked(port))]
                else:
                    steps = [("contract check", lambda: clear_error(port)), *messages,
                             ("case brief", lambda: case_brief(port, model_expected=False))]
                for name, step in steps:
                    results.append(run_step(meter, f"{day}: {name}", 200.0, step))
    return results


def report(live: list[Result] | None, bad_days: list[Result], meter: Meter | None) -> str:
    """The worst first: values shown with confidence that are wrong."""
    results = (live or []) + bad_days
    wrong = [line for result in results for line in result.wrong]
    lines = ["", "WRONG VALUES OR ALL-CLEARS SHOWN: " + (str(len(wrong)) if wrong else "none")]
    lines += [f"  {line}" for line in wrong]

    def section(title: str, rows: list[Result]) -> None:
        lines.extend(["", title])
        for row in rows:
            lines.append(f"  {row.verdict:7} {row.name}: {row.seconds:.1f}s, {row.model_calls} model calls, "
                         f"{row.kariaa_calls} to Kariaa, {row.credits:.4f} credits. {row.detail}")

    if live is None:
        lines += ["", "The real services: not run. Add --live to run them; it spends credits."]
    else:
        section("The real services, on invented data", live)
    section("Bad days, faked: nothing was sent", bad_days)
    verdicts = Counter(result.verdict for result in results)
    lines += ["", ", ".join(f"{count} {verdict}" for verdict, count in sorted(verdicts.items()))]
    if meter is not None:
        lines.append(f"Outside calls: {len(meter.calls)} of {meter.max_calls}. Adaption credits, estimated: "
                     f"{meter.credits:.4f} of {meter.max_credits:.2f}.")
    lines += ["", BY_HAND]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="Also use the real services. This spends credits.")
    args = parser.parse_args(argv)
    live = meter = None
    if args.live:
        for key in KEYS:
            try:
                get_backend_api_key(key)
            except RuntimeError:
                print(f"{key} is not set, so nothing was run.")
                return 2
        meter = Meter()
        print(f"Limit of this run: {meter.max_credits:.2f} Adaption credits (estimated) and "
              f"{meter.max_calls} outside calls. It stops by itself.", flush=True)
        with meter.installed():
            live = run_live(meter)
    bad_days = run_bad_days()
    print(report(live, bad_days, meter))
    return 1 if any(result.verdict in ("FAIL", "NOT RUN") for result in (live or []) + bad_days) else 0


if __name__ == "__main__":
    raise SystemExit(main())
