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
import hashlib
import json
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


def passport_rule() -> Callable[[str], str]:
    """The passport rule of api/scam_check.py, the only plain text rule the project has."""
    from api import scam_check

    def signs(text: str) -> str:
        found = [
            {"label": "retention_of_identity_documents", "quote": warning["quote"]}
            for warning in scam_check.local_warnings(text, text)
            if warning["code"] == "original_passport_demand"
        ]
        return json.dumps({"signs": found}, ensure_ascii=False)

    return signs


def sample(items: list[dict], size: int) -> list[dict]:
    """A fixed subset, so models that cannot take all items are compared on the same ones.

    The same number per language, a third of them hard, each tier split between
    items with and without a sign as the whole tier is.
    """
    languages = sorted({item["lang"] for item in items})
    take = size // len(languages)
    if take < 1:
        raise ValueError(f"a sample needs at least one item per language, so {len(languages)} or more")
    picked: set[str] = set()
    for lang in languages:
        hard = round(take / 3)
        for tier, count in (("hard", hard), ("plain", take - hard)):
            pool = sorted((item for item in items if item["lang"] == lang and item["tier"] == tier),
                          key=lambda item: hashlib.sha256(item["id"].encode()).hexdigest())
            signed = [item for item in pool if item["signs"]]
            clear = [item for item in pool if not item["signs"]]
            with_sign = round(count * len(signed) / len(pool)) if pool else 0
            picked.update(item["id"] for item in signed[:with_sign] + clear[:count - with_sign])
    return [item for item in items if item["id"] in picked]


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
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--sample", type=int, help="ask only a fixed subset of this many items")
    parser.add_argument("--per-minute", type=float, help="most requests to start a minute, retries included")
    parser.add_argument("--prompt", choices=("long", "short"),
                        help="long: with definitions (default). short: as in the training rows, for a trained model")
    args = parser.parse_args()

    kind, _, name = args.model.partition(":")
    if kind == "rules":
        call = passport_rule()
    else:
        from warning_model import models

        if kind == "adaption":
            call = models.chat_completions(name)
        elif kind == "gemini":
            call = models.gemini(name)
        elif kind == "local" and args.url:
            call = models.chat_completions(name, args.url, api_key_env=None)
        else:
            parser.error("model must be rules, adaption:ID, gemini:ID, or local:NAME with --url")
        if args.per_minute:
            call = models.paced(call, args.per_minute)
        if kind != "local":
            call = models.patient(call)

    short = args.prompt == "short"
    prompt = str if kind == "rules" else build_short_prompt if short else build_prompt
    RESULTS.mkdir(exist_ok=True)
    name = args.model.replace(":", "_").replace("/", "_")
    out = RESULTS / f"{name}{'_short' if short and kind != 'rules' else ''}.jsonl"
    done = {row["id"]: row for row in load_jsonl(out) if row["answer"] is not None} if out.exists() else {}
    items = load_jsonl(TEST_SET)
    wanted = sample(items, args.sample) if args.sample else items
    todo = [item for item in wanted if item["id"] not in done]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for row in pool.map(lambda item: answer_item(item, call, prompt), todo):
            done[row["id"]] = row
            asked = sum(item["id"] in done for item in wanted)
            if asked % 20 == 0:
                print(f"{asked} of {len(wanted)}", flush=True)
            with out.open("w", encoding="utf-8") as handle:
                for item in items:
                    if item["id"] in done:
                        handle.write(json.dumps(done[item["id"]], ensure_ascii=False) + "\n")
    missing = sum(done[item["id"]]["answer"] is None for item in wanted)
    print(f"{out.name}: asked {len(todo)}, without an answer {missing} of {len(wanted)}")


if __name__ == "__main__":
    main()
