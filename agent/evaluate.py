"""Opt-in live run on testset/hard: the same two readings, before and after the agent.

    python -m agent.evaluate --live --cases H01 H05 H17 --out <directory outside the repo>

It costs provider credits; the tests run it only with a faked network. The two
readings of each case are recorded once and reused by later runs.

These are the repository's invented cases, so this run tells the agent so and it
takes a second look at them. A real upload never gets one.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import monotonic, sleep
from typing import Any, Sequence

from PIL import Image
import pymupdf

from agent import config, gate
from agent.capture import capture, recording
from agent.models import Model, ModelUnavailable, Usage, build_model
from agent.pages import READ_PDF_DPI
from agent.resolver import Agent, AgentDocument
from reader.adapters import ModelAdapter, parse_model_json_response
from reader.pipeline import DocumentReaderPipeline
from reader.prompts import build_extraction_prompt
from reader.schema import FACT_NAMES, RawFactExtraction

HARD = Path(__file__).resolve().parents[1] / "testset" / "hard"
MONEY = ("basic_pay", "allowances", "total_pay")


class _Logged:
    """Keep every answer a model gives, for the saved raw outputs."""

    def __init__(self, inner: Model, log: list[dict[str, Any]]) -> None:
        self.inner, self.log = inner, log
        self.provider, self.model_id = inner.provider, inner.model_id

    def _record(self, kind: str, request: Any, call: Any) -> Any:
        started = monotonic()
        entry = {"model": self.model_id, "kind": kind, "request": request}
        try:
            entry["answer"] = call()
            return entry["answer"]
        except ModelUnavailable as exc:
            entry["failed"] = str(exc)
            raise
        finally:
            entry["seconds"] = round(monotonic() - started, 1)
            self.log.append(entry)

    def complete_json(self, prompt: str, *, images: Sequence[bytes], text: str | None, timeout: float) -> str:
        return self._record(
            "read", {"images": len(images), "prompt_end": prompt[-300:]},
            lambda: self.inner.complete_json(prompt, images=images, text=text, timeout=timeout),
        )

    def choose_tools(self, system: str, user: str, tools: list, *, timeout: float) -> list[tuple[str, dict]]:
        return self._record(
            "plan", json.loads(user),
            lambda: self.inner.choose_tools(system, user, tools, timeout=timeout),
        )


class _Reader(ModelAdapter):
    """The normal full-page reading, with the reader's own prompt and token counts."""

    def __init__(
        self, model: Model, family: str, saved: dict[str, str], upload: gate.Upload, retries: int = 4,
    ) -> None:
        self.model, self.family, self.model_id = model, family, model.model_id
        self.saved, self.upload, self.retries = saved, upload, retries

    def read_document(self, pages, mode, language_hint="ar", document_kind="contract"):
        if mode not in self.saved:
            prompt = build_extraction_prompt(mode=mode, language_hint=language_hint)
            request = gate.Read(prompt, tuple(page.png_bytes for page in pages), None)
            for attempt in range(self.retries):
                try:
                    self.saved[mode] = gate.send(self.model, request, self.upload, 90)
                    break
                except ModelUnavailable as exc:
                    print(f"    {self.model_id}: {exc} (attempt {attempt + 1})", flush=True)
                    if attempt + 1 == self.retries:
                        raise
                    sleep(65 if exc.rate_limited else 20)
        return parse_model_json_response(self.saved[mode])


def truth_table() -> dict[str, Any]:
    """The repository's own invented cases, by name."""
    return json.loads((HARD / "truth.json").read_text(encoding="utf-8"))


def case_pdf(case: str) -> bytes:
    """The case's page images as one PDF that renders back to the same pixels."""
    with pymupdf.open() as document:
        for path in sorted((HARD / "cases" / case).glob("page_*.png")):
            with Image.open(path) as image:
                width, height = image.size
            page = document.new_page(width=width * 72 / READ_PDF_DPI, height=height * 72 / READ_PDF_DPI)
            page.insert_image(page.rect, filename=str(path))
        return document.tobytes()


def score(name: str, fact: dict[str, Any], truth: Any) -> str:
    """right, cannot_verify, wrong (shown as read) or missed (shown as not stated)."""
    status, value, unit = fact["status"], fact["value"], fact["unit"]
    if status == "cannot_verify":
        return "cannot_verify"
    if truth == "not stated":
        return "right" if status == "not_stated" else "wrong"
    if status == "not_stated":
        return "missed"
    if name in MONEY:
        amount, currency = str(truth).split()
        ok = value == float(amount) and unit == f"{currency}/month"
    elif name == "daily_hours":
        ok = (value == truth and unit in (None, "hours/day")) or (unit == "hours/week" and value == truth * 6)
    elif name == "days_off":
        ok = (7 - value == truth) if unit == "working days/week" else value == truth
    elif name == "job_title":
        ok = str(value).strip().casefold().replace("_", " ") == str(truth).strip().casefold().replace("_", " ")
    else:
        ok = value == truth and type(value) is not str if isinstance(truth, bool) else value == truth
    return "right" if ok else "wrong"


def run_case(case: str, out: Path, args: argparse.Namespace) -> dict[str, Any]:
    # A name that is not on the list could point anywhere, and this run says its documents are invented.
    cases = truth_table()
    if case not in cases:
        raise ValueError(f"not a case in testset/hard: {case!r}")
    pdf = case_pdf(case)
    directory = out / case
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "contract.pdf").write_bytes(pdf)
    saved_path = directory / "readings.json"
    record = json.loads(saved_path.read_text(encoding="utf-8")) if saved_path.is_file() else {
        "first": {}, "second": {}, "models": [args.first, args.second], "usage": {},
    }
    reading_usage = Usage()
    upload = gate.upload_of(dict(zip(("model_a", "model_b"), record["models"])), invented=True)
    if not upload.readers:
        raise ValueError(f"not two known readers: {record['models']}")
    adapters = []
    for slot, spec in zip(("first", "second"), record["models"]):
        provider, model_id = spec.split(":", 1)
        model = build_model(provider, model_id, reading_usage)
        assert model is not None
        adapters.append(_Reader(model, provider, record[slot], upload))
    started = monotonic()
    fresh = not (record["first"] and record["second"])
    try:
        with capture() as raw:
            reading = DocumentReaderPipeline(*recording(tuple(adapters))).read(directory / "contract.pdf").to_dict()
    finally:
        if fresh:
            record["usage"] = {"tokens": reading_usage.totals, "credits": reading_usage.credits(),
                               "seconds": round(monotonic() - started, 1)}
        saved_path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    if reading["quality"]["needs_retake"]:
        return {"case": case, "retake": [issue["message"] for issue in reading["quality"]["issues"]]}

    log: list[dict[str, Any]] = []
    usage = Usage()

    def build(provider: str, model_id: str) -> Model | None:
        model = build_model(provider, model_id, usage)
        return None if model is None else _Logged(model, log)

    source = AgentDocument("contract", reading, raw, pdf, ".pdf")
    started = monotonic()
    records: list[dict[str, Any]] = []
    (after,), trace = Agent(build=build).resolve([source], args.budget, invented=True, records=records)
    seconds = round(monotonic() - started, 1)

    truth = cases[case]["truth"]
    rows = []
    for before, now in zip(reading["facts"], after["facts"]):
        name = before["fact"]
        if name in FACT_NAMES:
            rows.append({
                "fact": name, "truth": truth[name],
                "before": score(name, before, truth[name]), "after": score(name, now, truth[name]),
                "value_before": [before["reading_a"], before["reading_b"]],
                "value_after": [now["status"], now["value"], now["unit"]],
            })
    result = {
        "case": case, "seconds": seconds, "credits": usage.credits(), "tokens": usage.totals,
        "reading_credits": record["usage"].get("credits"), "reading_seconds": record["usage"].get("seconds"),
        "facts": rows, "trace": trace, "guard": records,
    }
    (directory / f"agent_{args.label}.json").write_text(
        json.dumps({**result, "calls": log}, ensure_ascii=False, indent=1, default=str), encoding="utf-8",
    )
    return result


def summary(results: list[dict[str, Any]]) -> str:
    kinds = ("right", "cannot_verify", "wrong", "missed")
    lines = ["| Case | Facts | Right before → after | Cannot verify before → after | Wrong without warning before → after "
             "| Agent seconds | Agent credits | Two readings credits |", "|---|---:|---|---|---|---:|---:|---:|"]
    totals = {key: [0, 0] for key in kinds}
    count, credits = 0, 0.0
    for result in results:
        if "facts" not in result:
            lines.append(f"| {result['case']} | - | retake requested | | | | | |")
            continue
        here = {key: [sum(row[when] == key for row in result["facts"]) for when in ("before", "after")]
                for key in kinds}
        for key in kinds:
            totals[key] = [a + b for a, b in zip(totals[key], here[key])]
        count += len(result["facts"])
        credits += result["credits"]
        wrong = [here["wrong"][i] + here["missed"][i] for i in (0, 1)]
        lines.append(
            f"| {result['case']} | {len(result['facts'])} | {here['right'][0]} → {here['right'][1]} "
            f"| {here['cannot_verify'][0]} → {here['cannot_verify'][1]} | {wrong[0]} → {wrong[1]} "
            f"| {result['seconds']} | {result['credits']:.4f} | {result['reading_credits'] or 0:.4f} |"
        )
    wrong = [totals["wrong"][i] + totals["missed"][i] for i in (0, 1)]
    lines.append(
        f"| **All** | {count} | {totals['right'][0]} → {totals['right'][1]} "
        f"| {totals['cannot_verify'][0]} → {totals['cannot_verify'][1]} | {wrong[0]} → {wrong[1]} "
        f"| | {credits:.4f} | |"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="Required: this spends provider credits.")
    parser.add_argument("--cases", nargs="+", default=[f"H{n:02}" for n in range(1, 21)])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--first", default="gemini:gemini-3.5-flash-lite")
    parser.add_argument("--second", default="adaption:deepseek-v4.1-flash-1017")
    parser.add_argument("--budget", type=float, default=config.TIME_BUDGET_SECONDS)
    parser.add_argument("--label", default="run", help="Name for this agent run's output files.")
    parser.add_argument("--pause", type=float, default=45.0, help="Seconds between cases: Adaption allows 25 requests a minute.")
    args = parser.parse_args(argv)
    if not args.live:
        parser.error("--live is required")
    unknown = sorted(set(args.cases) - set(truth_table()))
    if unknown:
        parser.error(f"not cases in testset/hard: {' '.join(unknown)}")
    results = []
    for index, case in enumerate(args.cases):
        if index:
            sleep(args.pause)
        print(f"{case} ...", flush=True)
        try:
            result = run_case(case, args.out, args)
        except ModelUnavailable as exc:
            print(f"    {case} not read: {exc}", flush=True)
            continue
        results.append(result)
        print(summary([result]).splitlines()[2], flush=True)
    table = summary(results)
    (args.out / f"table_{args.label}.md").write_text(table + "\n", encoding="utf-8")
    print(table)
    return 0


if __name__ == "__main__":
    sys.exit(main())
