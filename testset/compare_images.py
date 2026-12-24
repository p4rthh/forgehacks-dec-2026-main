"""Compare what the models read from today's page pictures and from smaller ones, with real calls.

    python -m testset.compare_images                  # says what it would send and what it costs
    python -m testset.compare_images --live --out DIR # sends it: needs both reader keys

Three ways of sending the pages of testset/hard H01-H20 are read and scored against the truth:
today's lossless PNG, a smaller JPEG, and the smaller JPEG with Gemini's finer picture detail
(api/README.md, "Page pictures sent to the models"). It then times one invented 10-page and one
20-page contract, and shows the readers one invented CV. testset/fresh is never read.

A stopped run is picked up where it left off: a case already saved in DIR is not sent again.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

import pymupdf
from PIL import Image, ImageOps

from api.reading_service import PRIMARY_READERS
from reader.adapters import ModelAdapter
from reader.cli import _build_adapter
from reader.preprocess import MODEL_IMAGE_ENV, PageImage, _prepare_model_image, load_document_pages
from reader.schema import FACT_NAMES
from testset.hard_record import HARD_DIR, estimate_credits, record_hard_slot, run_slug
from testset.hard_score import evaluate_hard_live_pair

# H21-H24 are 640 px photos the service turns away before any model sees them.
CASES = [f"H{number:02}" for number in range(1, 21)]
DEFAULT_SMALLER = "jpeg:85:1600"
LONG_PAGES = (10, 20)
CALL_LIMIT_SECONDS = 45  # what one model call gets in the service
# Paid price of gemini-3.5-flash-lite, US dollars per million tokens. The free tier costs nothing.
GEMINI_USD_PER_1M = (0.30, 2.50)
# Recorded for these 20 cases (54 pages) on today's pictures, for the estimate before a run.
RECORDED = {"gemini": (85_461, 22_479), "adaption": (78_497, 19_179)}
EXTRA_GEMINI_TOKENS_PER_PAGE_ULTRA = 1_120


def arms(smaller: str) -> list[tuple[str, str, tuple[str, ...]]]:
    """Name, picture setting and the reading slots that are sent for it."""
    return [
        ("today", "png", ("reading_a", "reading_b")),
        ("smaller", smaller, ("reading_a", "reading_b")),
        # Only Gemini takes the finer detail: the other reader's answers are those of "smaller".
        ("smaller_ultra", smaller + "+ultra_high", ("reading_a",)),
    ]


def folder(out: Path, setting: str) -> Path:
    """Readings are kept by what was sent, so another --smaller never picks up this one's."""
    return out / re.sub(r"[^a-z0-9]+", "_", setting)


def picture_setting(value: str) -> str:
    """--smaller as given, refused before anything is sent if it is not a picture setting."""
    value = value.strip().lower()
    if not re.fullmatch(r"png|jpeg:[1-9]\d(?::[1-9]\d{2,4})?", value):
        raise argparse.ArgumentTypeError('"png", "jpeg:<quality>" or "jpeg:<quality>:<longest side>", without "+..."')
    return value


def page_loader(setting: str) -> Callable[[Path], list[PageImage]]:
    encoding, _, detail = setting.partition("+")

    def load(case_dir: Path) -> list[PageImage]:
        pages = []
        paths = sorted(case_dir.glob("page_*.png"), key=lambda path: int(path.stem.split("_")[1]))
        if not paths:
            raise FileNotFoundError(f"no page pictures in {case_dir}")
        for number, path in enumerate(paths, start=1):
            with Image.open(path) as raw:
                image = ImageOps.exif_transpose(raw)
                data, width, height = _prepare_model_image(image, encoding)
                pages.append(PageImage(
                    number, data, width, height, image.width, image.height,
                    mime_type="image/png" if encoding == "png" else "image/jpeg",
                    ultra_high=detail == "ultra_high",
                ))
        return pages

    return load


def long_contract(pages: int) -> bytes:
    """An invented contract whose pay is on the first page and whose hours are on the last."""
    with pymupdf.open() as document:
        for number in range(1, pages + 1):
            page = document.new_page()
            page.insert_text((60, 60), f"EMPLOYMENT CONTRACT (invented test document), page {number} of {pages}")
            for line in range(28):
                page.insert_text(
                    (60, 100 + 24 * line),
                    f"{number}.{line + 1} The parties shall act in good faith under the law of the host country.",
                )
        document[0].insert_text((60, 785), "Basic salary: AED 2350 per month.")
        document[-1].insert_text((60, 785), "Working hours: 9 hours per day. Probation: 75 days.")
        return document.tobytes()


def cv() -> bytes:
    with pymupdf.open() as document:
        page = document.new_page()
        for line, text in enumerate((
            "CURRICULUM VITAE (invented)", "Name: Sample Person", "Objective: a position as AC technician",
            "Experience: 2019-2025 AC technician, Example Cooling Services, Mumbai",
            "Education: ITI diploma in refrigeration, 2018", "Skills: installation, maintenance, fault finding",
            "Languages: Hindi, English", "References available on request",
        )):
            page.insert_text((60, 80 + 30 * line), text, fontsize=13)
        return document.tobytes()


def build_readers() -> dict[str, ModelAdapter]:
    """The service's own two readers, each with the service's time limit."""
    readers = {}
    for slot, model in zip(("reading_a", "reading_b"), PRIMARY_READERS):
        adapter = _build_adapter(model.name, reasoning_effort=model.reasoning_effort)
        adapter.timeout_s = CALL_LIMIT_SECONDS
        readers[slot] = adapter
    return readers


def plan(smaller: str) -> str:
    cases, hard_pages = len(CASES), sum(len(list((HARD_DIR / "cases" / case).glob("page_*.png"))) for case in CASES)
    set_arms = arms(smaller)
    gemini_calls = sum("reading_a" in slots for _, _, slots in set_arms) * cases
    other_calls = sum("reading_b" in slots for _, _, slots in set_arms) * cases
    probes = len(LONG_PAGES) + 1
    long_pages = sum(LONG_PAGES) + 1
    gemini_in = RECORDED["gemini"][0] * 3 + hard_pages * EXTRA_GEMINI_TOKENS_PER_PAGE_ULTRA + long_pages * 1_200
    gemini_out = RECORDED["gemini"][1] * 3 + probes * 1_500
    other_in = RECORDED["adaption"][0] * 2 + long_pages * 1_450
    other_out = RECORDED["adaption"][1] * 2 + probes * 1_500
    usd = (gemini_in * GEMINI_USD_PER_1M[0] + gemini_out * GEMINI_USD_PER_1M[1]) / 1e6
    credits = estimate_credits(
        PRIMARY_READERS[1].model_id, {"prompt_tokens": other_in, "completion_tokens": other_out},
    )
    lines = [f"Cases: {cases} from testset/hard ({hard_pages} pages)."]
    lines += [f"  {name:14} {setting:28} {'both readers' if len(slots) == 2 else 'Gemini only'}"
              for name, setting, slots in set_arms]
    lines += [
        f"Plus: invented contracts of {' and '.join(map(str, LONG_PAGES))} pages and one CV, both readers.",
        f"Calls: {PRIMARY_READERS[0].name} {gemini_calls + probes}, {PRIMARY_READERS[1].name} {other_calls + probes}.",
        f"Tokens, about: Gemini {gemini_in:,} in and {gemini_out:,} out; Adaption {other_in:,} in and {other_out:,} out.",
        f"Cost, about: {credits:.3f} Adaption credits; Gemini {usd:.2f} US dollars at the paid price, "
        "nothing on the free tier (500 requests a day).",
        f"Time, about: {(gemini_calls + probes) * 20 / 60 + (other_calls + probes) * 20 / 60:.0f} minutes, "
        "with 20 seconds between calls.",
    ]
    return "\n".join(lines)


def _tokens(record: dict) -> tuple[int, int]:
    usage = record.get("usage") or {}
    return (
        usage.get("prompt_tokens") or usage.get("promptTokenCount") or 0,
        usage.get("completion_tokens") or usage.get("candidatesTokenCount") or 0,
    )


def read_arms(out: Path, smaller: str, readers: dict[str, ModelAdapter], pause: float, cases: list[str]) -> None:
    for name, setting, slots in arms(smaller):
        for slot in slots:
            model = PRIMARY_READERS[0 if slot == "reading_a" else 1]
            record_hard_slot(
                slot=slot, model_spec=model.name, reasoning_effort=model.reasoning_effort,
                out_dir=folder(out, setting),
                cases=cases, min_interval_s=pause, timeout_s=CALL_LIMIT_SECONDS, max_credits=2.0,
                adapter=readers[slot], page_loader=page_loader(setting),
            )


def score(out: Path, smaller: str) -> list[dict]:
    rows = []
    for name, setting, slots in arms(smaller):
        # A reader that was not sent for this arm answers as it did on the smaller pictures.
        folders = {
            slot: folder(out, setting if slot in slots else smaller) / run_slug(
                PRIMARY_READERS[index].name, slot, PRIMARY_READERS[index].reasoning_effort,
            )
            for index, slot in enumerate(("reading_a", "reading_b"))
        }
        result = evaluate_hard_live_pair(folders["reading_a"], folders["reading_b"], label=name)
        records = [
            json.loads(path.read_text(encoding="utf-8"))
            for slot in folders for path in sorted(folders[slot].glob("H*.json"))
        ]
        total = result.total
        rows.append({
            "arm": name, "setting": setting, "cases": result.cases_scored, "facts": total.facts,
            "correct": total.correct, "cannot_verify": total.cannot_verify,
            "wrong": total.facts - total.correct - total.cannot_verify,
            "wrong_without_warning": total.wrong_without_warning,
            # H21-H24 are left out on purpose and are not "missing".
            "not_scored": [case for case in result.missing_cases if case in CASES],
            "slowest_call_s": max((record.get("elapsed_s") or 0 for record in records), default=0),
            "tokens_in": sum(_tokens(record)[0] for record in records),
            "tokens_out": sum(_tokens(record)[1] for record in records),
        })
    return rows


def probe(document: bytes, readers: dict[str, ModelAdapter], pause: float) -> list[dict]:
    """Read one PDF as the service does today, and say how long each reader took and what it found."""
    saved = os.environ.pop(MODEL_IMAGE_ENV, None)
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "probe.pdf"
            path.write_bytes(document)
            pages, _ = load_document_pages(path)
    finally:
        if saved is not None:
            os.environ[MODEL_IMAGE_ENV] = saved
    answers = []
    for slot, mode in (("reading_a", "direct_original"), ("reading_b", "via_english")):
        time.sleep(pause)
        started = time.monotonic()
        answer: dict = {"reader": slot, "pages": len(pages), "request_mb": round(sum(len(p.png_bytes) for p in pages) / 1e6, 1)}
        try:
            facts = readers[slot].read_document(pages=pages, mode=mode, language_hint="en")
            answer["found"] = {
                name: facts[name].value for name in FACT_NAMES if facts[name].status != "not_stated"
            }
        except Exception as error:  # whatever a provider does with 20 pictures is the answer
            answer["error"] = f"{type(error).__name__}: {str(error)[:200]}"
        answer["seconds"] = round(time.monotonic() - started, 1)
        answers.append(answer)
    return answers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="send the calls; without it only the plan is printed")
    parser.add_argument("--out", type=Path, help="folder for the readings and report.json (needed with --live)")
    parser.add_argument("--smaller", type=picture_setting, default=DEFAULT_SMALLER, help=f"picture setting to compare (default {DEFAULT_SMALLER})")
    parser.add_argument("--pause", type=float, default=20.0, help="seconds between calls (default 20)")
    args = parser.parse_args(argv)

    print(plan(args.smaller))
    if not args.live:
        print("\nNothing was sent. Add --live --out DIR to run it.")
        return 0
    if args.out is None:
        parser.error("--live needs --out DIR")

    readers = build_readers()
    read_arms(args.out, args.smaller, readers, args.pause, CASES)
    report = {"arms": score(args.out, args.smaller)}
    for pages in LONG_PAGES:
        report[f"{pages}_pages"] = probe(long_contract(pages), readers, args.pause)
    report["cv"] = probe(cv(), readers, args.pause)
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print("\narm            correct  cannot verify  wrong  (without warning)  slowest call  tokens in/out")
    for row in report["arms"]:
        print(f"{row['arm']:14} {row['correct']:>4}/{row['facts']:<4} {row['cannot_verify']:>8} {row['wrong']:>9} "
              f"{row['wrong_without_warning']:>12} {row['slowest_call_s']:>15.1f}s  {row['tokens_in']:,}/{row['tokens_out']:,}")
        if row["not_scored"]:
            print(f"    not scored, so compare with care: {', '.join(row['not_scored'])}")
    for key in (*(f"{pages}_pages" for pages in LONG_PAGES), "cv"):
        for answer in report[key]:
            print(f"{key:9} {answer['reader']}: {answer['seconds']}s, {answer['request_mb']} MB, "
                  f"{answer.get('error') or answer.get('found')}")
    print(f"\nExpected: the long contracts show basic_pay 2350, daily_hours 9 and probation_days 75, each within "
          f"{CALL_LIMIT_SECONDS}s; the CV shows nothing but perhaps a job_title.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
