"""Opt-in live run of three invented pairs, each fact set against the truth.

Without --port it starts the service in this process, so it can also report the
models called and the credits they used. It is excluded from CI.
"""

import argparse
from contextlib import contextmanager, nullcontext
from decimal import Decimal
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
from threading import Thread, enumerate as threads
from time import monotonic
from typing import Iterator
from urllib.error import HTTPError
from uuid import uuid4

from agent.config import CREDITS_PER_MILLION
from api import reading_service
from api.check_server import DEFAULT_ORIGIN, CheckServer
from api.formats import FACT_NAMES
from api.reading_service import TESTSET
from engine.compare import in_kind_benefits

PAIRS = (1, 3, 5)
MAX_CREDITS = 10.0


def fixture_inputs(index: int) -> list[tuple[str, Path]]:
    directory = TESTSET / "promises" / f"promise_{index:03}"
    promise = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    contract_dir = TESTSET / "cases" / promise["paired_contract_case"]
    contract = json.loads((contract_dir / "metadata.json").read_text(encoding="utf-8"))
    if promise.get("invented") is not True or contract.get("invented") is not True:
        raise ValueError("Smoke test accepts checked-in invented fixtures only")
    promise_path = directory / promise["promise_file"]
    field = "promise_text" if promise_path.suffix.lower() == ".txt" else "promise_file"
    return [(field, promise_path), ("contract_file", contract_dir / contract["contract_file"])]


def truth(index: int) -> tuple[dict, dict]:
    """What the promise and the contract of one invented pair really say."""
    directory = TESTSET / "promises" / f"promise_{index:03}"
    case = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))["paired_contract_case"]
    promise = json.loads((directory / "ground_truth.json").read_text(encoding="utf-8"))["facts"]
    contract = json.loads((TESTSET / "cases" / case / "ground_truth.json").read_text(encoding="utf-8"))
    return promise, contract["contract"]


def expects_retake(index: int) -> bool:
    """True when the pair's contract is a fixture photo that the service is meant to send back."""
    directory = TESTSET / "promises" / f"promise_{index:03}"
    case = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))["paired_contract_case"]
    contract = json.loads((TESTSET / "cases" / case / "metadata.json").read_text(encoding="utf-8"))
    return contract.get("expected_needs_retake") is True


def intended_retake(index: int, status: int, payload: dict) -> bool:
    """True only for a retake of the contract alone, on a fixture made to be retaken."""
    documents = {issue["document"] for issue in payload.get("issues", [])}
    return (
        status == 422 and payload.get("error") == "needs_retake"
        and documents == {"contract"} and expects_retake(index)
    )


def _plain(value: object) -> object:
    if isinstance(value, bool) or value is None:
        return type(value).__name__, value  # True must not equal 1
    if isinstance(value, (int, float)):
        return float(value)
    return re.sub(r"[\W_]+", "", str(value).casefold())


def judge(read: dict, expected: dict) -> str:
    """"right", "cannot_verify", or "WRONG": a confident answer that is not the truth."""
    if read["status"] == "cannot_verify":
        return "cannot_verify"
    if read["status"] != expected["status"]:
        return "WRONG"
    if read["status"] == "not_stated":
        return "right"
    same = all(_plain(read.get(key)) == _plain(expected.get(key)) for key in ("value", "unit"))
    return "right" if same else "WRONG"


def _is_amount(fact: dict) -> bool:
    return fact["status"] == "read" and type(fact["value"]) in (int, float)


def check_sum(total: dict, expected: dict) -> str:
    """A total the code worked out is not a reading: check its sum against the document's parts.

    Those are its basic pay plus its stated cash allowances; benefits in kind add nothing.
    """
    basic, allowances = expected["basic_pay"], expected["allowances"]
    if not _is_amount(basic):
        return "cannot be checked: the document states no plain basic pay"
    cash = None
    if _is_amount(allowances):
        if allowances["unit"] == basic["unit"] or (allowances["value"] == 0 and allowances["unit"] is None):
            cash = allowances["value"]
    elif allowances["status"] == "read" and in_kind_benefits(allowances["value"]):
        cash = 0
    if cash is None:
        return "cannot be checked: the document states no allowances that settle a cash total"
    amount = float(Decimal(str(basic["value"])) + Decimal(str(cash)))
    wanted = {"value": int(amount) if amount.is_integer() else amount, "unit": basic["unit"]}
    adds_up = all(_plain(total.get(key)) == _plain(wanted[key]) for key in wanted)
    return (
        f"{'adds up' if adds_up else 'DOES NOT ADD UP'}: basic pay plus stated cash allowances "
        f"is {wanted['value']!r} {wanted['unit']}"
    )


def credits(calls: list[tuple]) -> float:
    """An estimate from the token counts. Gemini's free tier costs no credits."""
    total = 0.0
    for name, _seconds, _outcome, usage in calls:
        price = CREDITS_PER_MILLION.get(name.partition(":")[2])
        if price and usage:
            total += (usage.get("prompt_tokens", 0) * price[0] + usage.get("completion_tokens", 0) * price[1]) / 1e6
    return total


def multipart(fields: list[tuple[str, Path]]) -> tuple[str, bytes]:
    boundary = "samedeal-" + uuid4().hex
    parts = []
    for field, path in fields:
        name = f'Content-Disposition: form-data; name="{field}"'
        if field.endswith("_file"):
            name += f'; filename="fixture{path.suffix}"'
        parts.extend([f"--{boundary}\r\n{name}\r\n\r\n".encode(), path.read_bytes(), b"\r\n"])
    parts.append(f"--{boundary}--\r\n".encode())
    return f"multipart/form-data; boundary={boundary}", b"".join(parts)


class _GeminiDown:
    """Stands in for Gemini: every call is turned away as unavailable, and none is sent."""

    def read_document(self, **_request: object) -> None:
        raise HTTPError("", 503, "forced off by the smoke run", {}, None)


@contextmanager
def gemini_off() -> Iterator[None]:
    """Force Gemini down with the backup pair turned on, to prove the backup works."""
    adapter, setting = reading_service._adapter, os.environ.get(reading_service.BACKUP_ENV)
    reading_service._adapter = lambda model: _GeminiDown() if model.provider == "gemini" else adapter(model)
    os.environ[reading_service.BACKUP_ENV] = "1"
    try:
        yield
    finally:
        reading_service._adapter = adapter
        if setting is None:
            del os.environ[reading_service.BACKUP_ENV]
        else:
            os.environ[reading_service.BACKUP_ENV] = setting


@contextmanager
def own_service() -> Iterator[tuple[int, list[tuple]]]:
    """The live service on a free loopback port, and the list its model calls go into."""
    calls: list[tuple] = []
    reading_service.model_call_observer = lambda *call: calls.append(call)
    try:
        readers = reading_service.configured_readers(fake=False)
        with CheckServer(("127.0.0.1", 0), readers, frozenset({DEFAULT_ORIGIN})) as server:
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
            thread.start()
            try:
                yield server.server_port, calls
            finally:
                server.shutdown()
                thread.join()
    finally:
        reading_service.model_call_observer = None


def run(port: int, calls: list[tuple] | None = None, pairs: tuple[int, ...] = PAIRS) -> None:
    totals = dict.fromkeys(("right", "cannot_verify", "WRONG"), 0)
    missed_retakes = []
    for index in pairs:
        if calls is not None and credits(calls) >= MAX_CREDITS:
            raise SystemExit(f"Stopped: {credits(calls):.4f} credits used, the limit is {MAX_CREDITS}.")
        media_type, body = multipart(fixture_inputs(index))
        first_call = len(calls) if calls is not None else 0
        started = monotonic()
        connection = HTTPConnection("127.0.0.1", port, timeout=175)
        try:
            connection.request("POST", "/api/checks", body, {"Content-Type": media_type})
            response = connection.getresponse()
            payload = json.load(response)
        finally:
            connection.close()
        seconds = monotonic() - started
        if calls is not None:  # a call the check gave up on is still spending: wait and count it
            for thread in threads():
                if thread.name == reading_service.MODEL_CALL_THREAD:
                    thread.join(reading_service.model_timeout_seconds())
        made = calls[first_call:] if calls is not None else []
        print(f"Pair {index:02d} | {seconds:.1f}s | HTTP {response.status}")
        for name, call_seconds, outcome, _usage in made:
            print(f"  call {name} {call_seconds:.1f}s {outcome}")
        if response.status != 200:
            issues = ", ".join(f"{issue['document']} {issue['code']}" for issue in payload.get("issues", []))
            print(f"  {payload['error']}" + (f" ({issues})" if issues else ""))
            if intended_retake(index, response.status, payload):
                print("  as intended: this fixture's contract is a photo that must be taken again")
                continue
            raise SystemExit(1)
        if expects_retake(index):
            missed_retakes.append(index)
            print("  NOT AS INTENDED: this fixture's contract should have been sent back")
        if payload["invented"]:
            raise SystemExit("Server is in fixture mode; no live reading was run.")
        facts = {item["fact"]: item for item in payload["facts"]}
        if set(facts) != set(FACT_NAMES):
            raise SystemExit("Endpoint did not return the eleven comparison verdicts.")
        promise_truth, contract_truth = truth(index)
        for fact in FACT_NAMES:
            row = facts[fact]
            verdict = row["status"] + (f" ({row['change_direction']})" if "change_direction" in row else "")
            sides, sums = [], []
            for side, document in (("promise", promise_truth), ("contract", contract_truth)):
                if fact == "total_pay" and row[side]["status"] == "read" and row[side].get("worked_out"):
                    sides.append(f"{side}: worked out by code, below")
                    sums.append(
                        f"  {fact} worked out ({side}): {row[side]['value']!r} {row[side]['unit']} | "
                        f"{check_sum(row[side], document)}"
                    )
                    continue
                expected = document[fact]
                result = judge(row[side], expected)
                totals[result] += 1
                shown = row[side]["value"] if row[side]["status"] == "read" else row[side]["status"]
                wanted = expected["value"] if expected["status"] == "read" else expected["status"]
                sides.append(f"{side} {result}: {shown!r} (truth {wanted!r})")
            print(f"  {fact}: {verdict} | {' | '.join(sides)}", *sums, sep="\n")
        if calls is not None:
            print(f"  credits (estimated from tokens): {credits(made):.4f}")
    print(f"Readings: {totals['right']} right, {totals['cannot_verify']} cannot verify, {totals['WRONG']} WRONG")
    if calls is not None:
        print(f"Credits in this run (estimated from tokens): {credits(calls):.4f}")
    if missed_retakes:
        raise SystemExit(f"Not sent back for a retake: pairs {missed_retakes}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Confirm that paid model calls may be made.")
    parser.add_argument("--port", type=int, help="Use a service already running on this port.")
    parser.add_argument("--pairs", type=int, nargs="+", default=PAIRS, help="Invented pair numbers.")
    parser.add_argument(
        "--gemini-off", action="store_true", help="Force Gemini down with the backup pair turned on.",
    )
    args = parser.parse_args()
    if not args.live:
        parser.error("--live is required")
    if args.port is not None:
        if args.gemini_off:
            parser.error("--gemini-off cannot reach into a running service; drop --port")
        run(args.port, pairs=tuple(args.pairs))
        return
    with gemini_off() if args.gemini_off else nullcontext(), own_service() as (port, calls):
        run(port, calls, tuple(args.pairs))


if __name__ == "__main__":
    main()
