"""One-off: ask Adaption's qwen3.5-397b for the sentences the training rows are built from.

    python -m warning_model.train.draft_phrases

This is the only step that calls a model. Its output, phrases_raw.json, is kept
in git, and build.py turns it into train.jsonl offline. The model is never shown
the test set: its wording comes from the labelling guide alone.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from warning_model import models
from warning_model.labels import LABELS

HERE = Path(__file__).resolve().parent
OUT = HERE / "phrases_raw.json"
GUIDE = HERE.parent / "guide.md"
MODEL = "qwen3.5-397b"

LANGUAGES = {
    "en": "English",
    "hi": "Hindi in Devanagari script",  # REVIEW: model-written Hindi, not yet checked by a person
    "hinglish": "Hinglish (Hindi written in Latin letters, mixed with English words)",  # REVIEW
    "ar": "Arabic",
}

# Ordinary sentences are asked for in groups, so that near-misses are well covered.
NEGATIVE_GROUPS = {
    "denials": (
        "protections, bans and denials that mention a risky thing but protect the worker: the passport stays with "
        "the worker or must not be kept; no fee is charged; do not pay any agent; no pay is deducted; the worker "
        "is free to go out and keep their phone; nobody can be forced to do overtime; no threats or penalties"
    ),
    "normal_terms": (
        "ordinary fair terms: the employer pays visa, medical, ticket and permits; pay every month into the "
        "worker's bank; statutory social insurance; 8 to 10 hour days with a weekly day off; paid voluntary "
        "overtime; passport copy requested; original passport shown at an interview or handed over briefly for "
        "visa stamping with a stated return; notice periods; probation; leave; change of duties only with "
        "written consent"
    ),
    "neutral": (
        "neutral job advertisement and contract sentences with no risk at all: greetings, role, city, salary "
        "figure, interview date, documents to bring as copies, uniform, accommodation and food provided free, "
        "contract length, contact person, signatures, governing law, confidentiality, duties of the job"
    ),
}


def guide_section(label: str) -> str:
    text = GUIDE.read_text(encoding="utf-8")
    found = re.search(rf"^### {label}\n(.*?)(?=^##)", text, re.M | re.S)
    if not found:
        raise ValueError(f"guide.md has no section for {label}")
    return found[1].strip()


def sign_prompt(label: str, language: str, count: int) -> str:
    return (
        "We are building a text classifier that helps migrant workers notice warning signs before they accept a job.\n"
        f"Write {count} different sentences in {language}. Each is either a clause from an employment contract or a "
        "line from a recruiter's chat message, and each clearly shows the sign below and no other warning sign.\n\n"
        f"Sign: {label}\n{guide_section(label)}\n\n"
        "Vary the wording, sentence shape, job, city, amount, name and tone widely: formal, casual, polite, "
        "disguised as a benefit, short, long. Never name a real company or person.\n"
        'Reply with JSON only: {"sentences": ["...", "..."]}'
    )


def negative_prompt(group: str, language: str, count: int) -> str:
    return (
        "We are building a text classifier that helps migrant workers notice warning signs before they accept a job.\n"
        f"Write {count} different sentences in {language}. Each is either a clause from an employment contract or a "
        "line from a recruiter's chat message, and none shows any warning sign under the guide below.\n\n"
        f"Cover: {NEGATIVE_GROUPS[group]}.\n\n"
        f"{GUIDE.read_text(encoding='utf-8')}\n\n"
        "Vary the wording, sentence shape, job, city, amount, name and tone widely. Never name a real company or "
        'person.\nReply with JSON only: {"sentences": ["...", "..."]}'
    )


def parse(answer: str) -> list[str]:
    value = json.loads(answer[answer.index("{"):answer.rindex("}") + 1])
    return [item.strip() for item in value["sentences"] if isinstance(item, str) and item.strip()]


def main() -> None:
    jobs = {f"{lang}/{label}": sign_prompt(label, name, 30) for lang, name in LANGUAGES.items() for label in LABELS}
    jobs |= {
        f"{lang}/{group}": negative_prompt(group, name, 40)
        for lang, name in LANGUAGES.items() for group in NEGATIVE_GROUPS
    }
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    call = models.patient(models.chat_completions(MODEL, temperature=0.9))

    def run(key: str) -> tuple[str, list[str] | None]:
        try:
            return key, parse(call(jobs[key]))
        except (RuntimeError, ValueError, KeyError, TypeError) as exc:
            print(f"{key}: no usable reply ({type(exc).__name__}: {exc})"[:200], flush=True)
            return key, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        for key, sentences in pool.map(run, [key for key in jobs if key not in done]):
            if sentences:
                done[key] = sentences
                OUT.write_text(json.dumps(done, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
                print(f"{key}: {len(sentences)}", flush=True)
    print(f"{len(done)} of {len(jobs)} groups written")


if __name__ == "__main__":
    main()
