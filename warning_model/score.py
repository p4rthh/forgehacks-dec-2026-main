"""Score saved replies against the test set: misses and false alarms per sign and language.

    python -m warning_model.score               # every file in warning_model/results/
    python -m warning_model.score --sample 60   # the same, on the fixed subset only
"""

from __future__ import annotations

import argparse
from pathlib import Path

from warning_model.check import apply_check, quote_span
from warning_model.labels import LABELS
from warning_model.run import RESULTS, TEST_SET, load_jsonl, sample

LANGUAGES = ("en", "hi", "hinglish", "ar")
TIERS = ("plain", "hard")


def _bucket() -> dict:
    return {"answered": 0, "exact": 0, "gold": 0, "missed": 0, "false": 0, "no_sign": 0, "no_sign_flagged": 0}


def _overlap(a: str, b: str, text: str) -> bool:
    """Whether the two quotes cover some of the same words of the item."""
    first, second = quote_span(a, text), quote_span(b, text)
    return bool(first and second) and first[0] < second[1] and second[0] < first[1]


def score(items: list[dict], rows: list[dict]) -> dict:
    """Items with no usable reply are counted apart and never scored as "no sign"."""
    replies = {row["id"]: row["answer"] for row in rows}
    total = {"items": len(items), "answered": 0, "exact": 0, "with_sign": 0, "with_sign_flagged": 0,
             "no_sign": 0, "no_sign_flagged": 0,
             "quotes_dropped": 0, "found_right_words": 0, "found": 0}
    labels = {label: {"gold": 0, "missed": 0, "false": 0} for label in LABELS}
    languages = {lang: _bucket() for lang in LANGUAGES}
    tiers = {tier: _bucket() for tier in TIERS}
    for item in items:
        answer = replies.get(item["id"])
        checked = apply_check(answer, item["text"]) if answer is not None else None
        if checked is None or checked["state"] != "checked":
            continue
        gold = {sign["label"] for sign in item["signs"]}
        said = {sign["label"] for sign in checked["signs"]}
        groups = [languages[item["lang"]]] + ([tiers[item["tier"]]] if item.get("tier") in tiers else [])
        for group in groups:
            group["answered"] += 1
            group["exact"] += gold == said
            if not gold:
                group["no_sign"] += 1
                group["no_sign_flagged"] += bool(said)
        total["answered"] += 1
        total["exact"] += gold == said
        total["quotes_dropped"] += checked["dropped"]
        if gold:
            total["with_sign"] += 1
            total["with_sign_flagged"] += bool(said)
        else:
            total["no_sign"] += 1
            total["no_sign_flagged"] += bool(said)
        for label in LABELS:
            for bucket in [labels[label], *groups]:
                bucket["gold"] += label in gold
                bucket["missed"] += label in gold - said
                bucket["false"] += label in said - gold
        for label in gold & said:
            total["found"] += 1
            total["found_right_words"] += any(
                _overlap(a["quote"], b["quote"], item["text"])
                for a in item["signs"] if a["label"] == label
                for b in checked["signs"] if b["label"] == label
            )
    return {"total": total, "labels": labels, "languages": languages, "tiers": tiers}


def _rate(part: int, whole: int) -> str:
    return f"{part}/{whole} ({100 * part / whole:.0f}%)" if whole else "0/0"


def report(results: dict[str, dict]) -> str:
    names = list(results)
    lines = ["| Measure | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]

    def row(title, value):
        lines.append(f"| {title} | " + " | ".join(value(results[name]) for name in names) + " |")

    row("Items answered", lambda r: _rate(r["total"]["answered"], r["total"]["items"]))
    row("Exactly right set of signs", lambda r: _rate(r["total"]["exact"], r["total"]["answered"]))
    row("Items with a sign that got any flag",
        lambda r: _rate(r["total"]["with_sign_flagged"], r["total"]["with_sign"]))
    row("No-sign items wrongly flagged", lambda r: _rate(r["total"]["no_sign_flagged"], r["total"]["no_sign"]))
    row("Found signs quoting the right words",
        lambda r: _rate(r["total"]["found_right_words"], r["total"]["found"]))
    row("Signs dropped by the code check", lambda r: str(r["total"]["quotes_dropped"]))
    for tier in TIERS:
        row(f"{tier} items: exactly right", lambda r, tier=tier: _rate(
            r["tiers"][tier]["exact"], r["tiers"][tier]["answered"]))
        row(f"{tier} items: missed, false alarms", lambda r, tier=tier: (
            f"{r['tiers'][tier]['missed']}/{r['tiers'][tier]['gold']}, {r['tiers'][tier]['false']}"))
        row(f"{tier} items: no-sign flagged", lambda r, tier=tier: _rate(
            r["tiers"][tier]["no_sign_flagged"], r["tiers"][tier]["no_sign"]))
    for label in LABELS:
        row(f"{label}: missed, false alarms", lambda r, label=label: (
            f"{r['labels'][label]['missed']}/{r['labels'][label]['gold']}, {r['labels'][label]['false']}"))
    for lang in LANGUAGES:
        row(f"{lang}: missed, false alarms", lambda r, lang=lang: (
            f"{r['languages'][lang]['missed']}/{r['languages'][lang]['gold']}, {r['languages'][lang]['false']}"))
        row(f"{lang}: no-sign items flagged", lambda r, lang=lang: _rate(
            r["languages"][lang]["no_sign_flagged"], r["languages"][lang]["no_sign"]))
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=int, help="score only the subset run.py --sample asks")
    args = parser.parse_args()
    items = load_jsonl(TEST_SET)
    if args.sample:
        items = sample(items, args.sample)
    results = {path.stem: score(items, load_jsonl(path)) for path in sorted(Path(RESULTS).glob("*.jsonl"))}
    print(report(results))


if __name__ == "__main__":
    main()
