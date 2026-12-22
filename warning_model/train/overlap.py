"""How close any training text comes to a test text, exact or nearly.

    python -m warning_model.train.overlap

Likeness is the share of 5-character runs two texts have in common (Jaccard),
after case, punctuation and spacing are removed. `inside` is the share of the
shorter text's runs found in the longer one, which catches a test sentence
reused inside a longer row.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

from warning_model.run import TEST_SET, load_jsonl

TRAIN_SET = Path(__file__).resolve().parent / "train.jsonl"
NEAR_LIKENESS = 0.5
NEAR_INSIDE = 0.7
SIZE = 5


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split())


def runs(text: str) -> frozenset[str]:
    text = plain(text)
    return frozenset(text[i:i + SIZE] for i in range(max(1, len(text) - SIZE + 1)))


def compare(a: frozenset[str], b: frozenset[str]) -> tuple[float, float]:
    shared = len(a & b)
    return shared / len(a | b), shared / min(len(a), len(b))


def too_close(a: frozenset[str], b: frozenset[str]) -> bool:
    likeness, inside = compare(a, b)
    return likeness >= NEAR_LIKENESS or inside >= NEAR_INSIDE


def report(train_texts: list[str], test_texts: list[str]) -> dict:
    test_runs = [runs(text) for text in test_texts]
    test_plain = {plain(text) for text in test_texts}
    exact = near = 0
    highest_likeness = highest_inside = 0.0
    for text in train_texts:
        exact += plain(text) in test_plain
        mine = runs(text)
        scores = [compare(mine, other) for other in test_runs]
        highest_likeness = max(highest_likeness, max(score[0] for score in scores))
        highest_inside = max(highest_inside, max(score[1] for score in scores))
        near += any(too_close(mine, other) for other in test_runs)
    return {
        "training_rows": len(train_texts), "test_items": len(test_texts), "exact": exact, "near": near,
        "highest_likeness": round(highest_likeness, 3), "highest_inside": round(highest_inside, 3),
    }


def main() -> None:
    print(report([row["text"] for row in load_jsonl(TRAIN_SET)], [item["text"] for item in load_jsonl(TEST_SET)]))


if __name__ == "__main__":
    main()
