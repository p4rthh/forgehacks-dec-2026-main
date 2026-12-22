"""The fresh cases, their truth and the hard-set scorer agree. No model is called.

Nothing here rebuilds the pages: the committed images are the test data.
"""

from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path

from PIL import Image

from engine.compare import compare
from reader.schema import FACT_NAMES
from testset import hard_score
from testset.fresh.specs import CASES, NS, ORDER
from testset.hard_score import convert_hard_value, evaluate_hard_live_pair

HERE = Path(__file__).resolve().parent
TRUTH = json.loads((HERE / "truth.json").read_text(encoding="utf-8"))


def test_the_mix_the_ticket_asks_for() -> None:
    assert len(TRUTH) == 12
    assert Counter(case["case_type"] for case in TRUTH.values()) == {
        "typed_fill": 3, "stamped": 3, "phone_photo_1280": 3, "handwriting_style": 3,
    }
    assert len({case["country"] for case in TRUTH.values()}) >= 5
    assert {case["promise_relation"] for case in TRUTH.values()} == {"equal", "worse", "better"}


def test_every_page_is_present_and_large_enough() -> None:
    for case_id, case in TRUTH.items():
        assert case_id == case["case_id"] and case_id.startswith("H")  # the recorder loads H*.json
        pages = sorted((HERE / "cases" / case_id).glob("page_*.png"))
        assert [page.name for page in pages] == [f"page_{n}.png" for n in range(1, case["num_pages"] + 1)]
        assert 2 <= len(pages) <= 4
        for page in pages:
            with Image.open(page) as image:
                long_side = max(image.size)
                assert long_side >= 1280
                if case["case_type"] == "phone_photo_1280":
                    assert long_side == 1280  # the same size as the hard set's slice, or the two cannot be compared


def test_truth_is_what_was_filled_in() -> None:
    assert list(ORDER) == list(FACT_NAMES)
    for spec in CASES:
        case = TRUTH[spec.case_id]
        assert case["truth"] == dict(zip(ORDER, spec.truth))
        assert case["promise"] == dict(zip(ORDER, spec.promise))
        message = (HERE / case["promise_file"]).read_text(encoding="utf-8")
        assert message == spec.message + "\n"


def test_values_are_in_the_scorer_format() -> None:
    for case in TRUTH.values():
        for values in (case["truth"], case["promise"]):
            for fact, value in values.items():
                convert_hard_value(fact, value, source_label=case["case_id"])


def test_every_stated_fact_has_words_and_a_page() -> None:
    for case in TRUTH.values():
        for fact, value in case["truth"].items():
            found = case["evidence"][fact]
            if value == NS:
                assert found is None, (case["case_id"], fact)
                continue
            assert found, (case["case_id"], fact)
            assert all(item["text"] and 1 <= item["page"] <= case["num_pages"] for item in found)


def test_the_languages_disagree_only_where_the_form_says_which_one_counts() -> None:
    assert any(spec.ar_en_disagree for spec in CASES)  # the ticket asks for it
    for spec in CASES:
        if spec.ar_en_disagree:
            assert spec.form == "kuwait_visa20_scan", spec.case_id  # prints that the Arabic text prevails
            assert spec.english and set(spec.ar_en_disagree) <= set(ORDER)


def test_each_relation_label_is_what_the_comparison_finds() -> None:
    for case_id, case in TRUTH.items():
        readings = []
        for values in (case["promise"], case["truth"]):
            facts = [
                asdict(convert_hard_value(fact, value, source_label=case_id, verbatim_promise_line=True))
                for fact, value in values.items()
            ]
            readings.append({"facts": facts})
        found = {row.get("change_direction") for row in compare(*readings)}
        expected = "worse" if "worse" in found else "better" if "better" in found else "equal"
        assert case["promise_relation"] == expected, (case_id, found)


def test_total_pay_adds_up() -> None:
    def amount(value: str) -> float:
        return 0 if value == NS else float(value.split()[0])

    for case in TRUTH.values():
        for values in (case["truth"], case["promise"]):
            if values["basic_pay"] == NS:
                assert values["total_pay"] == NS
            else:
                assert amount(values["total_pay"]) == amount(values["basic_pay"]) + amount(values["allowances"])


def test_the_hard_set_scorer_reads_every_case(tmp_path: Path, monkeypatch) -> None:
    """Records built from the truth go through the real scorer and count every fact once."""
    runs = []
    for slot, model in (("a", "gemini:offline-a"), ("b", "adaption:claude-offline-b")):
        run = tmp_path / slot
        run.mkdir()
        for case_id, case in TRUTH.items():
            facts = {
                fact: asdict(convert_hard_value(fact, value, source_label=case_id))
                for fact, value in case["truth"].items()
            }
            record = {"case_id": case_id, "model": model, "facts": facts}
            (run / f"{case_id}.json").write_text(json.dumps(record), encoding="utf-8")
        runs.append(run)
    payloads = []
    check = hard_score.check_readings

    def spy(*args, **kwargs):
        payloads.append(check(*args, **kwargs))
        return payloads[-1]

    monkeypatch.setattr(hard_score, "check_readings", spy)
    result = evaluate_hard_live_pair(*runs, hard_dir=HERE)
    assert not result.missing_cases
    assert result.cases_scored == 12
    assert result.total.facts == 12 * len(FACT_NAMES)
    assert result.total.wrong_without_warning == 0
    assert result.total.wrong_with_warning == 0
    assert result.total.correct + result.total.cannot_verify == result.total.facts
    # The reader may refuse to call a term absent, but it may never refuse a term the case states.
    for case_id, payload in zip(sorted(TRUTH), payloads, strict=True):
        for row in payload["facts"]:
            if hard_score._classify_outcome(row) == "cannot_verify":
                assert TRUTH[case_id]["truth"][row["fact"]] == NS, (case_id, row["fact"])
