"""Opt-in smoke run for three invented pairs with live provider configuration."""

import argparse
from http.client import HTTPConnection
import json
from pathlib import Path
from time import monotonic
from uuid import uuid4

from api.formats import FACT_NAMES
from api.reading_service import TESTSET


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


def run(port: int) -> None:
    for index in (1, 3, 5):
        media_type, body = multipart(fixture_inputs(index))
        started = monotonic()
        connection = HTTPConnection("127.0.0.1", port, timeout=175)
        try:
            connection.request("POST", "/api/checks", body, {"Content-Type": media_type})
            response = connection.getresponse()
            payload = json.load(response)
        finally:
            connection.close()
        seconds = monotonic() - started
        if response.status != 200:
            print(f"Pair {index:02d} | {seconds:.1f}s | HTTP {response.status} | {payload['error']}")
            raise SystemExit(1)
        if payload["invented"]:
            raise SystemExit("Server is in fixture mode; no live reading was run.")
        facts = {item["fact"]: item["status"] for item in payload["facts"]}
        if set(facts) != set(FACT_NAMES):
            raise SystemExit("Endpoint did not return the eleven comparison verdicts.")
        print(f"Pair {index:02d} | {seconds:.1f}s")
        for fact in FACT_NAMES:
            print(f"  {fact}: {facts[fact]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--live", action="store_true", help="Confirm that the service may make paid model calls.")
    args = parser.parse_args()
    if not args.live:
        parser.error("--live is required")
    run(args.port)


if __name__ == "__main__":
    main()
