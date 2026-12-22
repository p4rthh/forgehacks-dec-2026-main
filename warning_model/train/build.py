"""Compose the training rows from the reviewed sentences. No network, same output every run.

    python -m warning_model.train.build

phrases_raw.json holds what the model wrote. curation.json holds every human-readable
correction made after reading it: sentences dropped, and sentences that show
another or an extra sign. A sentence too close to a test item is left out.
"""

from __future__ import annotations

import collections
import json
import random
import re
from pathlib import Path

from warning_model.check import build_short_prompt, find_quote
from warning_model.labels import LABELS
from warning_model.run import TEST_SET, load_jsonl
from warning_model.train.draft_phrases import NEGATIVE_GROUPS
from warning_model.train.overlap import TRAIN_SET, runs, too_close

HERE = Path(__file__).resolve().parent
LANGUAGES = ("en", "hi", "hinglish", "ar")
SIGN_ROWS = 380
NO_SIGN_ROWS = 220
SEED = 20261221

# Openings that show no sign, so a quote is not always the whole text.
OPENINGS = {
    "en": ["Clause 4: ", "12. ", "Hello, ", "Please note: ", "Dear candidate, ", "Note - ", "Update: "],
    "hi": ["धारा 4: ", "12. ", "नमस्ते, ", "ध्यान दें: ", "प्रिय उम्मीदवार, ", "सूचना - "],  # REVIEW
    "hinglish": ["Clause 4: ", "12. ", "Hello bhai, ", "Dhyan dein: ", "Sir, ", "Note - "],  # REVIEW
    "ar": ["البند 4: ", "12. ", "مرحبًا، ", "للعلم: ", "عزيزي المرشح، ", "ملاحظة: "],
}


def sentences() -> tuple[dict, dict, int]:
    """Sign and no-sign sentences per language, and how many were too close to the test set."""
    raw = json.loads((HERE / "phrases_raw.json").read_text(encoding="utf-8"))
    curation = json.loads((HERE / "curation.json").read_text(encoding="utf-8"))
    test = [runs(item["text"]) for item in load_jsonl(TEST_SET)]
    signs = {lang: [] for lang in LANGUAGES}
    plain = {lang: {group: [] for group in NEGATIVE_GROUPS} for lang in LANGUAGES}
    seen: set[str] = set()
    close = 0
    for key in sorted(raw):
        lang, group = key.split("/")
        for index, text in enumerate(raw[key]):
            if index in curation["drop"].get(key, []) or text in seen:
                continue
            seen.add(text)
            mine = runs(text)
            if any(too_close(mine, other) for other in test):
                close += 1
            elif group in LABELS:
                signs[lang].append((text, curation["signs"].get(key, {}).get(str(index), [group])))
            else:
                plain[lang][group].append(text)
    return signs, plain, close


def make_row(lang: str, parts: list[tuple[str, list[str]]], rng: random.Random) -> dict:
    rng.shuffle(parts)
    opening = rng.choice(OPENINGS[lang]) if rng.random() < 0.35 else ""
    text = opening + " ".join(sentence for sentence, _ in parts)
    signs: list[dict] = []
    for sentence, labels in parts:
        for label in labels:
            if label not in [sign["label"] for sign in signs]:
                signs.append({"label": label, "quote": sentence})
    signs.sort(key=lambda sign: text.index(sign["quote"]))
    return {
        "lang": lang, "text": text, "signs": signs,
        "prompt": build_short_prompt(text),
        "completion": json.dumps({"signs": signs}, ensure_ascii=False, separators=(",", ":")),
        **({"review": "REVIEW"} if lang in ("hi", "hinglish") else {}),
    }


def language_rows(lang: str, signs: list, plain: dict, rng: random.Random) -> list[dict]:
    used: collections.Counter = collections.Counter()

    def least_used(pool: list, key=lambda entry: entry) -> object:
        fewest = min(used[key(entry)] for entry in pool)
        choice = rng.choice([entry for entry in pool if used[key(entry)] == fewest])
        used[key(choice)] += 1
        return choice

    by_label = {label: [entry for entry in signs if label in entry[1]] for label in LABELS}
    every_plain = [sentence for group in NEGATIVE_GROUPS for sentence in plain[group]]
    rows: list[dict] = []
    texts: set[str] = set()

    def add(parts: list[tuple[str, list[str]]]) -> bool:
        row = make_row(lang, parts, rng)
        if row["text"] in texts or any(find_quote(sign["quote"], row["text"]) is None for sign in row["signs"]):
            return False
        texts.add(row["text"])
        rows.append(row)
        return True

    turn = 0
    while len(rows) < SIGN_ROWS:
        first = LABELS[turn % len(LABELS)]
        turn += 1
        parts = [least_used(by_label[first], key=lambda entry: entry[0])]
        if rng.random() < 0.25:
            other = rng.choice([label for label in LABELS if label not in parts[0][1]])
            second = least_used(by_label[other], key=lambda entry: entry[0])
            if second[0] != parts[0][0]:
                parts.append(second)
        # Harmless sentences beside a sign: mostly neutral, sometimes a fair term on another subject.
        for _ in range(rng.choice((0, 0, 1, 1, 2))):
            group = "neutral" if rng.random() < 0.8 else "normal_terms"
            parts.append((rng.choice(plain[group]), []))
        add(parts)
    while len(rows) < SIGN_ROWS + NO_SIGN_ROWS:
        count = rng.choice((1, 1, 1, 2, 2, 3))
        first = (least_used(every_plain), [])
        rest = rng.sample([sentence for sentence in every_plain if sentence != first[0]], count - 1)
        add([first] + [(sentence, []) for sentence in rest])
    return rows


def build() -> tuple[list[dict], int]:
    signs, plain, close = sentences()
    rng = random.Random(SEED)
    rows = [row for lang in LANGUAGES for row in language_rows(lang, signs[lang], plain[lang], rng)]
    test = [runs(item["text"]) for item in load_jsonl(TEST_SET)]
    rows = [row for row in rows if not any(too_close(runs(row["text"]), other) for other in test)]
    rng.shuffle(rows)
    return rows, close


def as_jsonl(rows: list[dict]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def main() -> None:
    rows, close = build()
    TRAIN_SET.write_text(as_jsonl(rows), encoding="utf-8")
    print(f"{len(rows)} rows written; {close} sentences left out as too close to the test set")
    for lang in LANGUAGES:
        mine = [row for row in rows if row["lang"] == lang]
        counts = collections.Counter(sign["label"] for row in mine for sign in row["signs"])
        print(lang, len(mine), "no sign", sum(not row["signs"] for row in mine), dict(sorted(counts.items())))


if __name__ == "__main__":
    main()
