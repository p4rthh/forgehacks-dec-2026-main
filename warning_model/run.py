"""Run one model over the frozen test set and keep its raw replies.

    python -m warning_model.run rules
    python -m warning_model.run adaption:qwen3.5-397b
    python -m warning_model.run gemini:gemini-3.5-flash-lite
    python -m warning_model.run local:NAME --url http://127.0.0.1:8080/v1

Replies are saved to warning_model/results/, so warning_model.score works offline.
An item with no reply is saved with a null answer and asked again on the next run.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from warning_model.check import build_prompt, build_short_prompt

HERE = Path(__file__).resolve().parent
TEST_SET = HERE / "testset" / "test.jsonl"
RESULTS = HERE / "results"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def passport_rule(path: str | None) -> Callable[[str], str]:
    """The passport rule of api/scam_check.py, the only plain text rule the project has."""
    if path:
        spec = importlib.util.spec_from_file_location("scam_check_rules", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    else:
        from api import scam_check as module

    def signs(text: str) -> str:
        found = [
            {"label": "retention_of_identity_documents", "quote": warning["quote"]}
            for warning in module.local_warnings(text, text)
            if warning["code"] == "original_passport_demand"
        ]
        return json.dumps({"signs": found}, ensure_ascii=False)

    return signs


def answer_item(item: dict, call: Callable[[str], str], prompt: Callable[[str], str]) -> dict:
    started = time.monotonic()
    try:
        answer, error = call(prompt(item["text"])), None
    except RuntimeError as exc:
        answer, error = None, str(exc)
    return {"id": item["id"], "answer": answer, "error": error, "seconds": round(time.monotonic() - started, 2)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("--url", help="base URL of a local OpenAI-style server")
    parser.add_argument("--rules-file", help="path to a scam_check.py not yet in this branch")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--prompt", choices=("long", "short"),
                        help="long: with definitions. short: as in the training rows (default for local models)")
    args = parser.parse_args()

    kind, _, name = args.model.partition(":")
    if kind == "rules":
        call = passport_rule(args.rules_file)
    else:
        from warning_model import models

        if kind == "adaption":
            call = models.patient(models.chat_completions(name))
        elif kind == "gemini":
            call = models.patient(models.gemini(name))
        elif kind == "local" and args.url:
            call = models.chat_completions(name, args.url, api_key_env=None)
        else:
            parser.error("model must be rules, adaption:ID, gemini:ID, or local:NAME with --url")

    short = args.prompt == "short" or (args.prompt is None and kind == "local")
    prompt = str if kind == "rules" else build_short_prompt if short else build_prompt
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{args.model.replace(':', '_').replace('/', '_')}.jsonl"
    done = {row["id"]: row for row in load_jsonl(out) if row["answer"] is not None} if out.exists() else {}
    items = load_jsonl(TEST_SET)
    todo = [item for item in items if item["id"] not in done]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for row in pool.map(lambda item: answer_item(item, call, prompt), todo):
            done[row["id"]] = row
            if len(done) % 25 == 0:
                print(f"{len(done)} of {len(items)}", flush=True)
            with out.open("w", encoding="utf-8") as handle:
                for item in items:
                    if item["id"] in done:
                        handle.write(json.dumps(done[item["id"]], ensure_ascii=False) + "\n")
    missing = sum(done[item["id"]]["answer"] is None for item in items)
    print(f"{out.name}: asked {len(todo)}, without an answer {missing} of {len(items)}")


if __name__ == "__main__":
    main()
