"""Offline unit tests for testset.hard_score."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image
import pymupdf

from reader.preprocess import DEFAULT_PDF_DPI
from reader.schema import FACT_NAMES
from testset.hard_score import (
    _bundle_pages_to_pdf,
    convert_hard_value,
    evaluate_hard_testset,
    validate_app_check_result,
    validate_app_retake_reply,
)


def _blank_png(path: Path, size: tuple[int, int]) -> None:
    Image.new("RGB", size, (245, 245, 242)).save(path, format="PNG")


def _all_not_stated() -> dict[str, object]:
    return {name: "not stated" for name in FACT_NAMES}


class HardScoreUnitTests(unittest.TestCase):
    def test_convert_hard_value_covers_all_fact_types(self):
        self.assertEqual(convert_hard_value("basic_pay", "not stated", source_label="t").status, "not_stated")
        self.assertEqual(convert_hard_value("basic_pay", "unreadable", source_label="t").status, "cannot_verify")

        pay = convert_hard_value("basic_pay", "1650 SAR", source_label="A1_H05")
        self.assertEqual((pay.status, pay.value, pay.unit), ("read", 1650, "SAR/month"))
        self.assertIn("1650 SAR/month", pay.source_text or "")

        hours = convert_hard_value("daily_hours", 8, source_label="A1_H05")
        self.assertEqual((hours.status, hours.value, hours.unit), ("read", 8, "hours/day"))

        off = convert_hard_value("days_off", 1, source_label="A1_H05")
        self.assertEqual((off.status, off.value, off.unit), ("read", 1, "days/week"))

        length = convert_hard_value("contract_length_months", 24, source_label="A1_H05")
        self.assertEqual((length.status, length.value, length.unit), ("read", 24, "months"))

        prob = convert_hard_value("probation_days", 90, source_label="A1_H05")
        self.assertEqual((prob.status, prob.value, prob.unit), ("read", 90, "days"))

        job = convert_hard_value("job_title", "domestic_worker", source_label="A1_H05")
        self.assertEqual((job.status, job.value, job.unit), ("read", "domestic worker", None))

        fee = convert_hard_value("recruitment_fees_paid_by", "employer", source_label="A1_H05")
        self.assertEqual((fee.status, fee.value, fee.unit), ("read", "employer", None))

        pp = convert_hard_value("passport_kept_by_employer", False, source_label="A1_H05")
        self.assertEqual((pp.status, pp.value), ("read", False))

        ded = convert_hard_value("deductions_permitted", True, source_label="A1_H05")
        self.assertEqual((ded.status, ded.value), ("read", True))

    def test_bundle_pages_to_pdf_preserves_pixel_dimensions_at_default_dpi(self):
        with tempfile.TemporaryDirectory() as tmp:
            case_dir = Path(tmp)
            _blank_png(case_dir / "page_1.png", (463, 640))
            _blank_png(case_dir / "page_2.png", (925, 1280))
            pdf_bytes, count = _bundle_pages_to_pdf(case_dir)
            self.assertEqual(count, 2)
            with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
                self.assertEqual(len(doc), 2)
                p1 = doc[0].get_pixmap(dpi=DEFAULT_PDF_DPI, alpha=False)
                p2 = doc[1].get_pixmap(dpi=DEFAULT_PDF_DPI, alpha=False)
                self.assertLessEqual(abs(p1.width - 463), 1)
                self.assertLessEqual(abs(p1.height - 640), 1)
                self.assertLessEqual(abs(p2.width - 925), 1)
                self.assertLessEqual(abs(p2.height - 1280), 1)

    def test_app_view_validators(self):
        valid_result = {
            "id": "abc",
            "invented": True,
            "documents": {"promise": {"language": "en", "text": ""}, "contract": {"language": "ar", "text": ""}},
            "facts": [{"fact": name} for name in FACT_NAMES],
            "warnings": [],
        }
        self.assertEqual(validate_app_check_result(valid_result), [])
        bad_result = {**valid_result, "facts": [{"fact": "basic_pay"}]}
        self.assertTrue(validate_app_check_result(bad_result))

        valid_retake = {
            "error": "needs_retake",
            "needs_retake": True,
            "issues": [{
                "code": "low_resolution",
                "document": "contract",
                "page": 1,
                "message": "Retake photo.",
                "details": {"reason": "too_small"},
            }],
        }
        self.assertEqual(validate_app_retake_reply(valid_retake), [])
        self.assertTrue(validate_app_retake_reply({**valid_retake, "issues": []}))

    def test_evaluate_hard_testset_gates_640px_and_5_page_and_flags_wrong_agree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "raw_outputs").mkdir()
            for cid, size, pages in (
                ("H01", (1000, 1400), 4),
                ("H02", (1000, 1400), 2),
                ("H05", (1000, 1400), 5),
                ("H21", (463, 640), 2),
            ):
                cdir = root / "cases" / cid
                cdir.mkdir(parents=True)
                for idx in range(1, pages + 1):
                    _blank_png(cdir / f"page_{idx}.png", size)

            truth = {
                "H01": {"case_id": "H01", "case_type": "printed", "template": "tpl_a", "num_pages": 4, "truth": _all_not_stated()},
                "H02": {"case_id": "H02", "case_type": "typed_fill", "template": "tpl_b", "num_pages": 2, "truth": _all_not_stated()},
                "H05": {"case_id": "H05", "case_type": "printed", "template": "tpl_a", "num_pages": 5, "truth": _all_not_stated()},
                "H21": {"case_id": "H21", "case_type": "phone_photo_640", "template": "tpl_c", "num_pages": 2, "truth": _all_not_stated()},
            }
            (root / "truth.json").write_text(json.dumps(truth), encoding="utf-8")

            csv_rows = []
            for cid, ctype, tpl in (
                ("H01", "printed", "tpl_a"),
                ("H02", "typed_fill", "tpl_b"),
                ("H05", "printed", "tpl_a"),
                ("H21", "phone_photo_640", "tpl_c"),
            ):
                for pfx in ("A1", "A2", "G1"):
                    payload = _all_not_stated()
                    if cid == "H02":
                        payload["deductions_permitted"] = True
                    (root / "raw_outputs" / f"{pfx}_{cid}.json").write_text(json.dumps(payload), encoding="utf-8")
                for fname in FACT_NAMES:
                    status = "WRONG_AGREE" if (cid == "H02" and fname == "deductions_permitted") else "CORRECT"
                    csv_rows.append({
                        "case_id": cid,
                        "case_type": ctype,
                        "country": "Test",
                        "template": tpl,
                        "field": fname,
                        "is_absent_truth": "True",
                        "ground_truth": "not stated",
                        "claude_run1": "True" if status == "WRONG_AGREE" else "not stated",
                        "claude_run2": "True" if status == "WRONG_AGREE" else "not stated",
                        "gemini_run1": "True" if status == "WRONG_AGREE" else "not stated",
                        "status_setup_A": status,
                        "status_setup_B": status,
                    })
            with (root / "results.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0].keys()))
                writer.writeheader()
                writer.writerows(csv_rows)

            report = evaluate_hard_testset(hard_dir=root)
            self.assertEqual(report.schema_errors, [])
            self.assertEqual((report.six_forty_caught, report.six_forty_total), (1, 1))
            self.assertEqual(report.too_many_pages_cases, ["H05"])
            by_id = {g.case_id: g for g in report.gates}
            self.assertEqual(by_id["H01"].http_status, 200)
            self.assertEqual(by_id["H02"].http_status, 200)
            self.assertEqual(by_id["H05"].error_code, "too_many_pages")
            self.assertEqual(by_id["H21"].error_code, "needs_retake")
            self.assertIn("too_small", by_id["H21"].retake_reasons)
            for setup in report.setups:
                self.assertEqual(setup.total.wrong_without_warning, 1)
                self.assertEqual(setup.total.false_warnings, 0)
                self.assertEqual(setup.new_wrong_vs_reader, [])
                self.assertEqual(setup.wrong_cases[0].case_id, "H02")
                self.assertEqual(setup.wrong_cases[0].fact, "deductions_permitted")


if __name__ == "__main__":
    unittest.main()
