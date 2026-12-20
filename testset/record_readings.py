"""Record raw readings from a live model adapter to disk for cross-model accuracy scoring."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from reader.cli import _build_adapter
from reader.preprocess import load_document_pages
from reader.schema import FACT_NAMES
from testset.generator import CASES_DIR

DEFAULT_OUT_DIR = Path(__file__).resolve().parent / "recorded_readings"


def record_slot(
    slot: str,
    model_spec: str,
    cases_dir: Path = CASES_DIR,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> list[Path]:
    """Run one live model adapter across all cases and save raw readings per case."""
    if slot not in {"reading_a", "reading_b"}:
        raise ValueError(f"slot must be 'reading_a' or 'reading_b', got {slot!r}")

    mode = "direct_original" if slot == "reading_a" else "via_english"
    adapter = _build_adapter(model_spec)
    case_dirs = sorted(p for p in cases_dir.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    if not case_dirs:
        raise FileNotFoundError(f"No cases found in {cases_dir}")

    saved: list[Path] = []
    for case_dir in case_dirs:
        meta = json.loads((case_dir / "metadata.json").read_text(encoding="utf-8"))
        contract_path = case_dir / meta["contract_file"]
        pages, _ = load_document_pages(contract_path)
        extracted = adapter.read_document(pages=pages, mode=mode, language_hint="ar")

        target_dir = out_dir / case_dir.name
        target_dir.mkdir(parents=True, exist_ok=True)
        target_file = target_dir / f"{slot}.json"
        payload = {
            "invented": True,
            "model": f"{adapter.family}:{adapter.model_id}",
            "mode": mode,
            "facts": {name: asdict(extracted[name]) for name in FACT_NAMES},
        }
        target_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        saved.append(target_file)
        print(f"Saved {slot} for {case_dir.name} ({adapter.family}:{adapter.model_id})")

    return saved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a live model adapter on testset cases and save readings.")
    parser.add_argument("--slot", required=True, choices=["reading_a", "reading_b"], help="Which reading slot to run.")
    parser.add_argument("--model", required=True, help="Adapter spec (<provider>:<model_id>).")
    parser.add_argument("--cases-dir", type=Path, default=CASES_DIR, help="Path to testset cases.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Directory to save recorded JSON files.")
    args = parser.parse_args(argv)

    record_slot(slot=args.slot, model_spec=args.model, cases_dir=args.cases_dir, out_dir=args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
