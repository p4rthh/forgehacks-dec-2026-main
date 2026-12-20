"""Offline tests for the invented SameDeal demo case (issue #45)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from reader.cli import _build_adapter
from reader.preprocess import load_document_pages
from testset.demo.run import DEMO_DIR, main as demo_main, run_demo


def test_demo_metadata_labelled_invented() -> None:
    expected = json.loads((DEMO_DIR / "expected.json").read_text(encoding="utf-8"))
    fixtures = json.loads((DEMO_DIR / "model_readings.json").read_text(encoding="utf-8"))
    assert expected["invented"] is True
    assert fixtures["invented"] is True
    assert fixtures["fixture_only"] is True
    assert set(expected["variants"].keys()) == {"main", "clean_photo", "english_promise"}


@pytest.mark.parametrize(
    "filename",
    [
        "promise_hinglish.png",
        "promise_english.png",
        "contract_photo.jpg",
        "contract_clean.jpg",
    ],
)
def test_demo_images_pass_offline_quality_gate(filename: str) -> None:
    path = DEMO_DIR / filename
    assert path.exists(), f"Missing demo asset: {path}"
    pages, report = load_document_pages(path, check_completeness=True)
    assert len(pages) == 1
    assert report.needs_retake is False, f"{filename} unexpectedly triggered retake: {report.issues}"


def test_demo_all_three_variants_pass_offline() -> None:
    results, ok = run_demo(demo_dir=DEMO_DIR, variant="all", live=False, verbose=False)
    assert ok is True, f"Demo failures: {[(r.name, r.failures) for r in results if not r.passed]}"
    assert len(results) == 3
    assert all(r.passed for r in results)
    assert all(r.core_ok == 11 and r.recruiter_ok == 3 and r.compare_ok == 11 for r in results)


def test_demo_cli_rejects_model_flag_without_live() -> None:
    rc = demo_main(["--model-a", "adaption:demo-model"])
    assert rc == 2


def test_demo_reuses_reader_cli_adapter_builder() -> None:
    adapter = _build_adapter("adaption:demo-test-model")
    assert adapter.family == "adaption"
    assert adapter.model_id == "demo-test-model"
