"""Run the case brief agent from the command line.

    python -m case_agent.run case.json        # one input file (see README.md)
    python -m case_agent.run --samples OUT    # the six invented cases

Uses ADAPTION_API_KEY from the environment. Without it, the template brief is printed.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from case_agent import samples
from case_agent.agent import DEFAULT_MODEL, adaption_model, run_agent
from case_agent.brief import as_text
from case_agent.sources import search_from_env


def credits(usage: dict) -> float:
    """Credits for one reply of the default model, from Adaption's published price per million tokens."""
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    fresh = (usage.get("prompt_tokens") or 0) - cached
    return (fresh * 0.30 + cached * 0.006 + (usage.get("completion_tokens") or 0) * 1.20) / 1_000_000


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path)
    parser.add_argument("--samples", type=Path, help="write the six invented briefs to this folder")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    if (args.input is None) == (args.samples is None):
        parser.error("give one input file or --samples")

    key, usage = os.environ.get("ADAPTION_API_KEY"), []
    model = adaption_model(key, args.model, usage) if key else None
    search = search_from_env()

    if args.input:
        brief = run_agent(json.loads(args.input.read_text(encoding="utf-8")), model, search=search)
        print(json.dumps(brief, ensure_ascii=False, indent=2))
        return

    args.samples.mkdir(parents=True, exist_ok=True)
    for case_id, data in samples.inputs().items():
        before = len(usage)
        brief = run_agent(data, model, search=search)
        cost = sum(credits(u) for u in usage[before:]) if args.model == DEFAULT_MODEL else 0
        (args.samples / f"{case_id}.json").write_text(
            json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
        (args.samples / f"{case_id}.txt").write_text(
            f"{as_text(brief, 'en')}\n{as_text(brief, 'hi')}", encoding="utf-8")
        stats, run = brief["stats"], brief["run"]
        print(f"{case_id}: {run['outcome']} {run['error'] or ''} steps={run['steps']} {run['seconds']}s "
              f"written={stats['written']} agent={stats['by_agent']} code={stats['by_code']} "
              f"removed={stats['removed']} search={run['searches']} model_credits={cost:.4f}")


if __name__ == "__main__":
    main()
