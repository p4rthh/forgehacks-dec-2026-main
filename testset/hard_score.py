"""Offline end-to-end replay scorer for the 24 hard contract cases in testset/hard/."""

from __future__ import annotations

from collections import defaultdict
import csv
from dataclasses import dataclass, field
import io
import json
from pathlib import Path
import re
import statistics
from threading import Thread
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image
import pymupdf

from api.check_server import DEFAULT_ORIGIN, MAX_PDF_PAGES, CheckServer
from api.checks import check_readings
from api.reading_service import CheckReaders
from reader.adapters import CallableAdapter
from reader.pipeline import DocumentReaderPipeline
from reader.preprocess import DEFAULT_PDF_DPI
from reader.promise import read_promise
from reader.schema import FACT_NAMES, RawFactExtraction
from testset.hard_record import load_hard_run_records, model_company

HARD_DIR = Path(__file__).resolve().parent / "hard"
HARD_SLICE_ORDER = (
    "printed",
    "typed_fill",
    "handwriting_style",
    "stamped",
    "phone_photo_1280",
    "phone_photo_640",
)
# Declared on 21 Dec 2026, before any reader change for the hard-set failures:
# odd-numbered cases may be used to design changes; even-numbered cases are held
# out and their numbers are the headline. Aggregate counts and the wrong-fact
# lists published in PR #25 covered all cases, so held-out is not fully blind.
HARD_TUNING_CASES = frozenset(f"H{n:02d}" for n in range(1, 25, 2))
HARD_HELD_OUT_CASES = frozenset(f"H{n:02d}" for n in range(2, 25, 2))

_MONEY_RE = re.compile(r"^(\d+(?:\.\d+)?)\s+([A-Z]{3})$")
_MONEY_FACTS = frozenset({"basic_pay", "allowances", "total_pay"})
_NUMERIC_UNITS = {
    "daily_hours": ("hours/day", "hours per day"),
    "days_off": ("days/week", "days off per week"),
    "contract_length_months": ("months", "months"),
    "probation_days": ("days", "days"),
}
_BOOL_PHRASES = {
    "passport_kept_by_employer": {
        True: "employer keeps passport",
        False: "employer does not keep passport",
    },
    "deductions_permitted": {
        True: "deductions permitted",
        False: "deductions prohibited",
    },
}


@dataclass
class HardBucket:
    cases: int = 0
    facts: int = 0
    correct: int = 0
    cannot_verify: int = 0
    wrong_without_warning: int = 0
    wrong_with_warning: int = 0
    false_warnings: int = 0
    reader_correct: int = 0
    reader_cv: int = 0
    reader_wrong_agree: int = 0

    def pct(self, count: int) -> float:
        return (100.0 * count / self.facts) if self.facts else 0.0


@dataclass
class HardCaseGate:
    case_id: str
    case_type: str
    num_pages: int
    http_status: int
    error_code: str | None
    retake_reasons: list[str]
    app_view_valid: bool


@dataclass
class HardWrongCase:
    setup: str
    case_id: str
    case_type: str
    template: str
    fact: str
    truth: Any
    reading_a: Any
    reading_b: Any
    reader_status: str
    api_outcome: str
    warned: bool
    gate_step: str


@dataclass
class HardSetupResult:
    name: str
    label: str
    by_slice: dict[str, HardBucket] = field(default_factory=lambda: defaultdict(HardBucket))
    by_fact: dict[str, HardBucket] = field(default_factory=lambda: defaultdict(HardBucket))
    total: HardBucket = field(default_factory=HardBucket)
    excl_640: HardBucket = field(default_factory=HardBucket)
    wrong_cases: list[HardWrongCase] = field(default_factory=list)
    new_wrong_vs_reader: list[HardWrongCase] = field(default_factory=list)


@dataclass
class HardReportData:
    setups: list[HardSetupResult]
    gates: list[HardCaseGate]
    schema_errors: list[str]
    six_forty_total: int
    six_forty_caught: int
    too_many_pages_cases: list[str]


def _promise_line(fact_name: str, raw_value: Any) -> str | None:
    if raw_value == "not stated" or raw_value is None:
        return None
    if fact_name in _MONEY_FACTS:
        match = _MONEY_RE.fullmatch(str(raw_value).strip())
        if match is not None:
            num = float(match.group(1))
            amount: int | float = int(num) if num.is_integer() else num
            return f"{fact_name.replace('_', ' ')}: {amount} {match.group(2)}/month"
    if fact_name in _NUMERIC_UNITS:
        _, prose_unit = _NUMERIC_UNITS[fact_name]
        return f"{fact_name.replace('_', ' ')}: {raw_value} {prose_unit}"
    if fact_name in _BOOL_PHRASES and isinstance(raw_value, bool):
        return f"{fact_name.replace('_', ' ')}: {_BOOL_PHRASES[fact_name][raw_value]}"
    if fact_name == "job_title":
        return f"job title: {str(raw_value).strip().replace('_', ' ')}"
    if fact_name == "recruitment_fees_paid_by":
        return f"recruitment fees paid by {str(raw_value).strip()}"
    return f"{fact_name.replace('_', ' ')}: {raw_value}"


def convert_hard_value(
    fact_name: str,
    raw_value: Any,
    *,
    source_label: str,
    verbatim_promise_line: bool = False,
) -> RawFactExtraction:
    """Convert one flat value from testset/hard truth/raw JSON into RawFactExtraction."""
    if raw_value == "not stated" or raw_value is None:
        return RawFactExtraction(fact=fact_name, status="not_stated")
    if raw_value == "unreadable":
        return RawFactExtraction(fact=fact_name, status="cannot_verify")

    def _src(body: str) -> str:
        if verbatim_promise_line:
            return _promise_line(fact_name, raw_value) or body
        return f"recorded {source_label}: {body}"

    if fact_name in _MONEY_FACTS:
        if not isinstance(raw_value, str):
            raise ValueError(f"{source_label}: expected money string for {fact_name}, got {raw_value!r}")
        match = _MONEY_RE.fullmatch(raw_value.strip())
        if match is None:
            raise ValueError(f"{source_label}: unexpected money format for {fact_name}: {raw_value!r}")
        num = float(match.group(1))
        amount: int | float = int(num) if num.is_integer() else num
        currency = match.group(2)
        return RawFactExtraction(
            fact=fact_name,
            status="read",
            value=amount,
            unit=f"{currency}/month",
            source_text=_src(f"{amount} {currency}/month"),
            page=1,
        )

    if fact_name in _NUMERIC_UNITS:
        unit, prose_unit = _NUMERIC_UNITS[fact_name]
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            raise ValueError(f"{source_label}: expected number for {fact_name}, got {raw_value!r}")
        return RawFactExtraction(
            fact=fact_name,
            status="read",
            value=raw_value,
            unit=unit,
            source_text=_src(f"{raw_value} {prose_unit}"),
            page=1,
        )

    if fact_name in _BOOL_PHRASES:
        if not isinstance(raw_value, bool):
            raise ValueError(f"{source_label}: expected bool for {fact_name}, got {raw_value!r}")
        phrase = _BOOL_PHRASES[fact_name][raw_value]
        return RawFactExtraction(
            fact=fact_name,
            status="read",
            value=raw_value,
            unit=None,
            source_text=_src(phrase),
            page=1,
        )

    if fact_name == "job_title":
        if not isinstance(raw_value, str) or not raw_value.strip():
            raise ValueError(f"{source_label}: expected job_title string, got {raw_value!r}")
        text_val = raw_value.strip().replace("_", " ")
        return RawFactExtraction(
            fact=fact_name,
            status="read",
            value=text_val,
            unit=None,
            source_text=_src(f"job title {text_val}"),
            page=1,
        )

    if fact_name == "recruitment_fees_paid_by":
        if not isinstance(raw_value, str) or not raw_value.strip():
            raise ValueError(f"{source_label}: expected recruitment_fees_paid_by string, got {raw_value!r}")
        val = raw_value.strip()
        return RawFactExtraction(
            fact=fact_name,
            status="read",
            value=val,
            unit=None,
            source_text=_src(f"recruitment fees paid by {val}"),
            page=1,
        )

    raise ValueError(f"Unknown fact name: {fact_name!r}")


def _raw_map_from_hard(
    raw_dict: dict[str, Any],
    *,
    source_label: str,
    verbatim_promise_line: bool = False,
) -> dict[str, RawFactExtraction]:
    return {
        fact_name: convert_hard_value(
            fact_name,
            raw_dict[fact_name],
            source_label=source_label,
            verbatim_promise_line=verbatim_promise_line,
        )
        for fact_name in FACT_NAMES
    }


def _matching_promise_text(truth: dict[str, Any]) -> str:
    lines = ["Invented matching promise for offline replay:"]
    for fact_name in FACT_NAMES:
        line = _promise_line(fact_name, truth[fact_name])
        if line is not None:
            lines.append(line)
    return "\n".join(lines)


def _bundle_pages_to_pdf(case_dir: Path) -> tuple[bytes, int]:
    page_paths = sorted(
        case_dir.glob("page_*.png"),
        key=lambda p: int(p.stem.split("_")[1]),
    )
    if not page_paths:
        raise FileNotFoundError(f"No page_*.png images found in {case_dir}")

    doc = pymupdf.open()
    try:
        pt_per_px = 72.0 / DEFAULT_PDF_DPI
        for img_path in page_paths:
            img_bytes = img_path.read_bytes()
            with Image.open(io.BytesIO(img_bytes)) as img:
                src_w, src_h = img.size
            pdf_rect = pymupdf.Rect(0, 0, src_w * pt_per_px, src_h * pt_per_px)
            pdf_page = doc.new_page(width=pdf_rect.width, height=pdf_rect.height)
            pdf_page.insert_image(pdf_rect, stream=img_bytes)
        return doc.tobytes(deflate=True), len(page_paths)
    finally:
        doc.close()


def _encode_multipart(parts: list[tuple[str, bytes, str | None]]) -> tuple[bytes, str]:
    boundary = "SameDealHardScoreBoundary"
    body = bytearray()
    for name, value, filename in parts:
        disposition = f'Content-Disposition: form-data; name="{name}"'
        if filename is not None:
            disposition += f'; filename="{filename}"'
        body.extend(f"--{boundary}\r\n{disposition}\r\n\r\n".encode("utf-8"))
        body.extend(value)
        body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))
    return bytes(body), f"multipart/form-data; boundary={boundary}"


def _post_check(port: int, parts: list[tuple[str, bytes, str | None]]) -> tuple[int, dict[str, Any]]:
    body, content_type = _encode_multipart(parts)
    req = Request(
        f"http://127.0.0.1:{port}/api/checks",
        data=body,
        headers={
            "Origin": DEFAULT_ORIGIN,
            "Content-Type": content_type,
            "Content-Length": str(len(body)),
        },
        method="POST",
    )
    try:
        response = urlopen(req, timeout=30)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.loads(response.read().decode("utf-8"))


def validate_app_check_result(payload: Any) -> list[str]:
    """Mirror web/src/lib/api/service-client.ts isCheckResult validation."""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["payload is not an object"]
    if not isinstance(payload.get("id"), str) or not payload["id"]:
        errors.append("id must be a non-empty string")
    if not isinstance(payload.get("invented"), bool):
        errors.append("invented must be a boolean")
    docs = payload.get("documents")
    if not isinstance(docs, dict) or not isinstance(docs.get("promise"), dict) or not isinstance(docs.get("contract"), dict):
        errors.append("documents.promise and documents.contract must be objects")
    facts = payload.get("facts")
    if not isinstance(facts, list):
        errors.append("facts must be a list")
    else:
        seen = [row.get("fact") for row in facts if isinstance(row, dict)]
        if len(seen) != len(FACT_NAMES) or set(seen) != set(FACT_NAMES):
            errors.append(f"facts must contain each canonical FACT_NAME once, got {seen}")
    if not isinstance(payload.get("warnings"), list):
        errors.append("warnings must be a list")
    return errors


def validate_app_retake_reply(payload: Any) -> list[str]:
    """Mirror web/src/lib/api/service-client.ts parseRetakeIssues validation."""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["retake payload is not an object"]
    if payload.get("error") != "needs_retake":
        errors.append(f"expected error='needs_retake', got {payload.get('error')!r}")
    if payload.get("needs_retake") is not True:
        errors.append("needs_retake must be true")
    issues = payload.get("issues")
    if not isinstance(issues, list) or not issues:
        errors.append("issues must be a non-empty list")
        return errors
    for idx, item in enumerate(issues):
        if not isinstance(item, dict):
            errors.append(f"issue[{idx}] is not an object")
            continue
        if not isinstance(item.get("code"), str) or not item["code"]:
            errors.append(f"issue[{idx}].code must be a non-empty string")
        if item.get("document") not in ("promise", "contract"):
            errors.append(f"issue[{idx}].document invalid: {item.get('document')!r}")
        page = item.get("page")
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            errors.append(f"issue[{idx}].page must be a positive int, got {page!r}")
        msg = item.get("message")
        if not isinstance(msg, str) or not msg.strip():
            errors.append(f"issue[{idx}].message must be a non-empty string")
        if not isinstance(item.get("details"), dict):
            errors.append(f"issue[{idx}].details must be an object")
    return errors


def _classify_outcome(row: dict[str, Any]) -> str:
    status = row["status"]
    if status == "cannot_verify":
        return "cannot_verify"
    if status == "same":
        return "same"
    if status == "changed":
        direction = row.get("change_direction")
        return direction if direction in ("worse", "better") else "changed_undetermined"
    if status == "missing":
        p_status = row["promise"]["status"]
        c_status = row["contract"]["status"]
        if p_status == "read" and c_status == "not_stated":
            return "missing_from_contract"
        if p_status == "not_stated" and c_status == "read":
            return "contract_only"
        if p_status == "not_stated" and c_status == "not_stated":
            return "neither_mentions"
    return f"unknown:{status}"


def _diagnose_gate_step(
    *,
    truth_val: Any,
    raw_a: Any,
    raw_b: Any,
    verified_status: str,
    api_outcome: str,
    warned: bool,
) -> str:
    both_agreed_wrong = raw_a == raw_b and raw_a not in ("not stated", "unreadable") and raw_a != truth_val
    if both_agreed_wrong:
        prefix = "reader_agreed_wrong -> verifier_accepted"
    elif verified_status == "read" and raw_a != raw_b:
        prefix = "reader_disagreed -> verifier_accepted"
    else:
        prefix = f"verifier_status={verified_status}"
    warn_step = "warning_emitted" if warned else "no_warning_emitted"
    return f"{prefix} -> engine_{api_outcome} -> {warn_step}"


def _load_reader_baseline(hard_dir: Path) -> dict[tuple[str, str], dict[str, str]]:
    baseline: dict[tuple[str, str], dict[str, str]] = {}
    csv_path = hard_dir / "results.csv"
    with csv_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            baseline[(row["case_id"], row["field"])] = {
                "A": row["status_setup_A"],
                "B": row["status_setup_B"],
            }
    return baseline


def evaluate_hard_testset(hard_dir: Path = HARD_DIR) -> HardReportData:
    """Replay all 24 hard cases offline through reader, engine, POST /api/checks, and app-view checks."""
    truth_map = json.loads((hard_dir / "truth.json").read_text(encoding="utf-8"))
    baseline = _load_reader_baseline(hard_dir)
    case_ids = sorted(truth_map.keys())
    if not case_ids:
        raise FileNotFoundError(f"No hard cases found in {hard_dir / 'truth.json'}")

    setup_specs = (
        ("A", "Setup A (claude-opus-5-5 x2: A1+A2)", "A1", "A2", "claude", "claude-opus-5-5-direct", "claude", "claude-opus-5-5-translate", False),
        ("B", "Setup B (claude-opus-5-5 + gemini-4-hydrogen-medium: A1+G1)", "A1", "G1", "claude", "claude-opus-5-5-direct", "gemini", "gemini-4-hydrogen-medium", True),
    )
    results_by_name = {
        spec[0]: HardSetupResult(name=spec[0], label=spec[1]) for spec in setup_specs
    }
    gates: list[HardCaseGate] = []
    schema_errors: list[str] = []
    too_many_pages_cases: list[str] = []
    six_forty_total = 0
    six_forty_caught = 0

    raw_cache: dict[tuple[str, str], dict[str, Any]] = {}
    for cid in case_ids:
        for prefix in ("A1", "A2", "G1"):
            raw_path = hard_dir / "raw_outputs" / f"{prefix}_{cid}.json"
            raw_cache[(prefix, cid)] = json.loads(raw_path.read_text(encoding="utf-8"))

    placeholder = CheckReaders(
        promise=lambda text=None, path=None: {},  # type: ignore[return-value]
        contract=lambda path: {},  # type: ignore[return-value]
        invented=True,
    )

    with CheckServer(("127.0.0.1", 0), placeholder, frozenset({DEFAULT_ORIGIN})) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            for cid in case_ids:
                meta = truth_map[cid]
                case_type = meta["case_type"]
                template = meta["template"]
                truth = meta["truth"]
                case_dir = hard_dir / "cases" / cid
                pdf_bytes, num_pages = _bundle_pages_to_pdf(case_dir)
                promise_text = _matching_promise_text(truth)

                promise_raw = _raw_map_from_hard(
                    truth,
                    source_label=f"promise-{cid}",
                    verbatim_promise_line=True,
                )
                p_adapter_a = CallableAdapter(
                    lambda pages, mode, lang, _m=promise_raw: _m,
                    family="truth_a",
                    model_id="matching-promise-a",
                )
                p_adapter_b = CallableAdapter(
                    lambda pages, mode, lang, _m=promise_raw: _m,
                    family="truth_b",
                    model_id="matching-promise-b",
                )

                for setup_name, _, pfx_a, pfx_b, fam_a, id_a, fam_b, id_b, require_diff in setup_specs:
                    setup_res = results_by_name[setup_name]
                    raw_a_dict = raw_cache[(pfx_a, cid)]
                    raw_b_dict = raw_cache[(pfx_b, cid)]
                    raw_a_map = _raw_map_from_hard(raw_a_dict, source_label=f"{pfx_a}_{cid}")
                    raw_b_map = _raw_map_from_hard(raw_b_dict, source_label=f"{pfx_b}_{cid}")

                    c_adapter_a = CallableAdapter(
                        lambda pages, mode, lang, _m=raw_a_map: _m,
                        family=fam_a,
                        model_id=id_a,
                    )
                    c_adapter_b = CallableAdapter(
                        lambda pages, mode, lang, _m=raw_b_map: _m,
                        family=fam_b,
                        model_id=id_b,
                    )

                    def _promise_reader(text=None, path=None, _pa=p_adapter_a, _pb=p_adapter_b):
                        return read_promise(
                            text=text,
                            path=path,
                            adapter_a=_pa,
                            adapter_b=_pb,
                            skip_models_on_retake=False,
                        ).to_dict()

                    def _contract_reader(
                        path,
                        _ca=c_adapter_a,
                        _cb=c_adapter_b,
                        _rd=require_diff,
                    ):
                        return DocumentReaderPipeline(
                            _ca,
                            _cb,
                            require_different_families=_rd,
                            skip_models_on_retake=False,
                        ).read(path, language_hint="ar").to_dict()

                    server.readers = CheckReaders(
                        promise=_promise_reader,
                        contract=_contract_reader,
                        invented=True,
                    )

                    parts: list[tuple[str, bytes, str | None]] = [
                        ("promise_text", promise_text.encode("utf-8"), None),
                        ("contract_file", pdf_bytes, f"{cid}.pdf"),
                    ]
                    status, payload = _post_check(server.server_port, parts)

                    if setup_name == "A":
                        error_code: str | None = None
                        retake_reasons: list[str] = []
                        app_errors: list[str] = []
                        if status == 200:
                            app_errors = validate_app_check_result(payload)
                        elif status == 422:
                            error_code = str(payload.get("error"))
                            if error_code == "needs_retake":
                                app_errors = validate_app_retake_reply(payload)
                                retake_reasons = sorted({
                                    str(issue.get("details", {}).get("reason"))
                                    for issue in payload.get("issues", [])
                                    if isinstance(issue, dict)
                                })
                            elif error_code == "too_many_pages":
                                too_many_pages_cases.append(cid)
                            else:
                                app_errors = [f"unexpected 422 error code: {error_code!r}"]
                        else:
                            app_errors = [f"unexpected HTTP status {status}: {payload}"]

                        for err in app_errors:
                            schema_errors.append(f"{cid} (HTTP {status}): {err}")

                        gates.append(
                            HardCaseGate(
                                case_id=cid,
                                case_type=case_type,
                                num_pages=num_pages,
                                http_status=status,
                                error_code=error_code,
                                retake_reasons=retake_reasons,
                                app_view_valid=not app_errors,
                            )
                        )
                        if case_type == "phone_photo_640":
                            six_forty_total += 1
                            if status == 422 and error_code == "needs_retake" and "too_small" in retake_reasons:
                                six_forty_caught += 1

                    # Apples-to-apples full-check replay across all 264 slots (even when gated at /api/checks).
                    if status == 200:
                        check_payload = payload
                    else:
                        p_reading = _promise_reader(text=promise_text)
                        c_reading = DocumentReaderPipeline(
                            c_adapter_a,
                            c_adapter_b,
                            require_different_families=require_diff,
                            skip_models_on_retake=False,
                        ).read(case_dir / "page_1.png", language_hint="ar").to_dict()
                        docs = {
                            "promise": {"language": p_reading["language_hint"], "text": ""},
                            "contract": {"language": c_reading["language_hint"], "text": ""},
                        }
                        check_payload = check_readings(p_reading, c_reading, docs, invented=True)
                        for err in validate_app_check_result(check_payload):
                            schema_errors.append(f"{cid} replay ({setup_name}): {err}")

                    c_facts_by_name = {
                        row["fact"]: row
                        for row in check_payload["facts"]
                    }
                    warning_facts = {w["fact"] for w in check_payload["warnings"]}

                    buckets_for_case = [setup_res.by_slice[case_type], setup_res.total]
                    if case_type != "phone_photo_640":
                        buckets_for_case.append(setup_res.excl_640)
                    for bucket in buckets_for_case:
                        bucket.cases += 1

                    for fact_name in FACT_NAMES:
                        truth_val = truth[fact_name]
                        expected_outcome = "neither_mentions" if truth_val == "not stated" else "same"
                        row = c_facts_by_name[fact_name]
                        api_outcome = _classify_outcome(row)
                        warned = fact_name in warning_facts
                        reader_status = baseline[(cid, fact_name)][setup_name]
                        contract_status = row["contract"]["status"]

                        fact_buckets = [*buckets_for_case, setup_res.by_fact[fact_name]]
                        for bucket in fact_buckets:
                            bucket.facts += 1
                            if reader_status == "CORRECT":
                                bucket.reader_correct += 1
                            elif reader_status == "CANNOT_VERIFY":
                                bucket.reader_cv += 1
                            elif reader_status == "WRONG_AGREE":
                                bucket.reader_wrong_agree += 1
                            if warned:
                                bucket.false_warnings += 1

                        if api_outcome == expected_outcome:
                            for bucket in fact_buckets:
                                bucket.correct += 1
                        elif api_outcome == "cannot_verify":
                            for bucket in fact_buckets:
                                bucket.cannot_verify += 1
                        else:
                            for bucket in fact_buckets:
                                if warned:
                                    bucket.wrong_with_warning += 1
                                else:
                                    bucket.wrong_without_warning += 1
                            wrong = HardWrongCase(
                                setup=setup_name,
                                case_id=cid,
                                case_type=case_type,
                                template=template,
                                fact=fact_name,
                                truth=truth_val,
                                reading_a=raw_a_dict[fact_name],
                                reading_b=raw_b_dict[fact_name],
                                reader_status=reader_status,
                                api_outcome=api_outcome,
                                warned=warned,
                                gate_step=_diagnose_gate_step(
                                    truth_val=truth_val,
                                    raw_a=raw_a_dict[fact_name],
                                    raw_b=raw_b_dict[fact_name],
                                    verified_status=contract_status,
                                    api_outcome=api_outcome,
                                    warned=warned,
                                ),
                            )
                            setup_res.wrong_cases.append(wrong)
                            if reader_status != "WRONG_AGREE":
                                setup_res.new_wrong_vs_reader.append(wrong)
        finally:
            server.shutdown()
            thread.join()

    return HardReportData(
        setups=[results_by_name["A"], results_by_name["B"]],
        gates=gates,
        schema_errors=schema_errors,
        six_forty_total=six_forty_total,
        six_forty_caught=six_forty_caught,
        too_many_pages_cases=too_many_pages_cases,
    )


def print_hard_report(report: HardReportData) -> bool:
    print("SameDeal Hard Contract End-to-End Replay (OFFLINE recorded readings, zero model calls)")
    print("Replay path: recorded JSON -> reader verifier -> engine -> POST /api/checks -> app-view check")

    for setup in report.setups:
        print(f"\n=== {setup.label} ===")
        print(
            f"{'Slice':<18} {'Cases':>5} {'Facts':>5} "
            f"{'Correct':>13} {'CannotVerify':>14} {'WrongNoWarn':>13} {'FalseWarn':>9} "
            f"{'ReaderOnlyWA':>13}"
        )
        for slice_name in HARD_SLICE_ORDER:
            b = setup.by_slice[slice_name]
            print(
                f"{slice_name:<18} {b.cases:>5} {b.facts:>5} "
                f"{b.correct:>5} ({b.pct(b.correct):>5.1f}%) "
                f"{b.cannot_verify:>5} ({b.pct(b.cannot_verify):>5.1f}%) "
                f"{b.wrong_without_warning:>5} ({b.pct(b.wrong_without_warning):>5.1f}%) "
                f"{b.false_warnings:>9} "
                f"{b.reader_wrong_agree:>5} ({b.pct(b.reader_wrong_agree):>5.1f}%)"
            )
        print("-" * 100)
        for label, b in (("Excl 640px", setup.excl_640), ("TOTAL", setup.total)):
            print(
                f"{label:<18} {b.cases:>5} {b.facts:>5} "
                f"{b.correct:>5} ({b.pct(b.correct):>5.1f}%) "
                f"{b.cannot_verify:>5} ({b.pct(b.cannot_verify):>5.1f}%) "
                f"{b.wrong_without_warning:>5} ({b.pct(b.wrong_without_warning):>5.1f}%) "
                f"{b.false_warnings:>9} "
                f"{b.reader_wrong_agree:>5} ({b.pct(b.reader_wrong_agree):>5.1f}%)"
            )

        print(f"\nBy fact ({setup.name}):")
        print(
            f"{'Fact':<26} {'n':>3} {'Correct':>12} {'CannotVerify':>13} "
            f"{'WrongNoWarn':>12} {'FalseWarn':>9} {'ReaderWA':>9}"
        )
        for fact_name in FACT_NAMES:
            b = setup.by_fact[fact_name]
            print(
                f"{fact_name:<26} {b.facts:>3} "
                f"{b.correct:>4} ({b.pct(b.correct):>5.1f}%) "
                f"{b.cannot_verify:>4} ({b.pct(b.cannot_verify):>5.1f}%) "
                f"{b.wrong_without_warning:>4} ({b.pct(b.wrong_without_warning):>5.1f}%) "
                f"{b.false_warnings:>9} "
                f"{b.reader_wrong_agree:>9}"
            )

        print(f"\nWrong-without-warning cases ({setup.name}): {len(setup.wrong_cases)}")
        for w in setup.wrong_cases:
            print(
                f"  - {w.case_id} [{w.case_type}/{w.template}] {w.fact}: "
                f"truth={w.truth!r} A={w.reading_a!r} B={w.reading_b!r} "
                f"(reader={w.reader_status}) | {w.gate_step}"
            )

    print(f"\n=== POST /api/checks Gate Summary (with #30 retake check & MAX_PDF_PAGES={MAX_PDF_PAGES}) ===")
    ok_200 = [g for g in report.gates if g.http_status == 200]
    retake_422 = [g for g in report.gates if g.http_status == 422 and g.error_code == "needs_retake"]
    too_many = [g for g in report.gates if g.http_status == 422 and g.error_code == "too_many_pages"]
    print(f"200 OK: {len(ok_200)}/24 | 422 needs_retake: {len(retake_422)}/24 | 422 too_many_pages: {len(too_many)}/24")
    if retake_422:
        for g in retake_422:
            print(f"  - {g.case_id} [{g.case_type}, {g.num_pages}p]: 422 needs_retake ({', '.join(g.retake_reasons)})")
    if too_many:
        for g in too_many:
            print(f"  - {g.case_id} [{g.case_type}, {g.num_pages}p]: 422 too_many_pages (exceeds api MAX_PDF_PAGES={MAX_PDF_PAGES})")
    print(f"640px retake catch rate: {report.six_forty_caught}/{report.six_forty_total}")

    new_wrong = sum(len(s.new_wrong_vs_reader) for s in report.setups)
    total_false_warn = sum(s.total.false_warnings for s in report.setups)
    passed = (
        not report.schema_errors
        and report.six_forty_caught == report.six_forty_total
        and new_wrong == 0
        and total_false_warn == 0
    )
    if report.schema_errors:
        print(f"FAIL: schema/app-view errors: {report.schema_errors}")
    elif not passed:
        print(
            f"FAIL (Hard end-to-end replay): 640px caught {report.six_forty_caught}/{report.six_forty_total}, "
            f"new wrong vs reader baseline {new_wrong}, false warnings {total_false_warn}."
        )
    else:
        print(
            f"PASS (Hard end-to-end replay): schema/app-view OK on all 24 cases, "
            f"640px caught {report.six_forty_caught}/{report.six_forty_total}, "
            f"new wrong vs reader baseline 0, false warnings 0."
        )
    return passed


@dataclass
class HardLivePairResult:
    label: str
    model_a: str
    model_b: str
    company_a: str
    company_b: str
    cases_scored: int = 0
    missing_cases: list[str] = field(default_factory=list)
    excl_640: HardBucket = field(default_factory=HardBucket)
    only_640: HardBucket = field(default_factory=HardBucket)
    total: HardBucket = field(default_factory=HardBucket)
    tuning: HardBucket = field(default_factory=HardBucket)
    held_out: HardBucket = field(default_factory=HardBucket)
    by_slice: dict[str, HardBucket] = field(default_factory=lambda: defaultdict(HardBucket))
    by_fact: dict[str, HardBucket] = field(default_factory=lambda: defaultdict(HardBucket))
    wrong_cases_excl_640: list[HardWrongCase] = field(default_factory=list)
    wrong_cases_640: list[HardWrongCase] = field(default_factory=list)
    a_median_s: float = 0.0
    a_max_s: float = 0.0
    a_credits: float = 0.0
    a_failed_calls: int = 0
    a_retried_errors: int = 0
    b_median_s: float = 0.0
    b_max_s: float = 0.0
    b_credits: float = 0.0
    b_failed_calls: int = 0
    b_retried_errors: int = 0
    pair_median_s: float = 0.0
    pair_max_s: float = 0.0

    @property
    def max_doc_s(self) -> float:
        return max(self.a_max_s, self.b_max_s)

    @property
    def total_credits(self) -> float:
        return self.a_credits + self.b_credits

    @property
    def wrong_excl_640_pct(self) -> float:
        return self.excl_640.pct(self.excl_640.wrong_without_warning)

    @property
    def passes_wrong_bar(self) -> bool:
        return self.cases_scored > 0 and self.wrong_excl_640_pct <= 2.0

    @property
    def passes_time_bar(self) -> bool:
        return self.cases_scored > 0 and self.max_doc_s <= 35.0


def _raw_map_from_extracted(facts_dict: dict[str, dict[str, Any]]) -> dict[str, RawFactExtraction]:
    parsed: dict[str, RawFactExtraction] = {}
    for fact_name in FACT_NAMES:
        entry = facts_dict.get(fact_name)
        if not isinstance(entry, dict):
            parsed[fact_name] = RawFactExtraction(fact=fact_name, status="not_stated")
            continue
        parsed[fact_name] = RawFactExtraction(
            fact=fact_name,
            status=entry["status"],
            value=entry.get("value"),
            unit=entry.get("unit"),
            source_text=entry.get("source_text"),
            page=entry.get("page"),
            from_header=bool(entry.get("from_header", False)),
            conditional_only=bool(entry.get("conditional_only", False)),
        )
    return parsed


def _summarize_extracted_fact(entry: dict[str, Any] | None) -> Any:
    if not isinstance(entry, dict):
        return "not stated"
    status = entry.get("status")
    if status == "not_stated":
        return "not stated"
    if status == "cannot_verify":
        return "unreadable"
    val = entry.get("value")
    unit = entry.get("unit")
    return f"{val} {unit}" if unit else val


def _extract_credits_from_record(rec: dict[str, Any]) -> float:
    reported = rec.get("reported_credits")
    if isinstance(reported, (int, float)) and not isinstance(reported, bool):
        return float(reported)
    estimated = rec.get("estimated_credits")
    if isinstance(estimated, (int, float)) and not isinstance(estimated, bool):
        return float(estimated)
    return 0.0


def evaluate_hard_live_pair(
    run_a_dir: Path,
    run_b_dir: Path,
    *,
    label: str | None = None,
    hard_dir: Path = HARD_DIR,
) -> HardLivePairResult:
    """Score a pair of recorded live hard-set runs through reader verifier, engine, and truth.json."""
    truth_map = json.loads((hard_dir / "truth.json").read_text(encoding="utf-8"))
    case_ids = sorted(truth_map.keys())
    recs_a, fails_a = load_hard_run_records(run_a_dir)
    recs_b, fails_b = load_hard_run_records(run_b_dir)

    sample_a = next(iter(recs_a.values()), {})
    sample_b = next(iter(recs_b.values()), {})
    model_a = str(sample_a.get("model") or (fails_a[0]["model"] if fails_a else run_a_dir.name))
    model_b = str(sample_b.get("model") or (fails_b[0]["model"] if fails_b else run_b_dir.name))
    fam_a, id_a = model_a.split(":", 1) if ":" in model_a else (model_a, model_a)
    fam_b, id_b = model_b.split(":", 1) if ":" in model_b else (model_b, model_b)
    comp_a = model_company(model_a)
    comp_b = model_company(model_b)

    if comp_a == comp_b:
        raise ValueError(
            f"Pair readers must come from different companies: got {model_a!r} ({comp_a}) and {model_b!r} ({comp_b})."
        )
    require_diff_fam = fam_a != fam_b

    res = HardLivePairResult(
        label=label or f"{model_a} (A) + {model_b} (B)",
        model_a=model_a,
        model_b=model_b,
        company_a=comp_a,
        company_b=comp_b,
        a_failed_calls=sum(1 for f in fails_a if not f.get("will_retry", False)),
        a_retried_errors=sum(1 for f in fails_a if f.get("will_retry", False)),
        b_failed_calls=sum(1 for f in fails_b if not f.get("will_retry", False)),
        b_retried_errors=sum(1 for f in fails_b if f.get("will_retry", False)),
    )

    a_times: list[float] = []
    b_times: list[float] = []
    pair_times: list[float] = []

    for cid in case_ids:
        rec_a = recs_a.get(cid)
        rec_b = recs_b.get(cid)
        if rec_a is None or rec_b is None:
            res.missing_cases.append(cid)
            continue

        meta = truth_map[cid]
        case_type = meta["case_type"]
        template = meta["template"]
        truth = meta["truth"]
        case_dir = hard_dir / "cases" / cid

        if isinstance(rec_a.get("elapsed_s"), (int, float)):
            a_times.append(float(rec_a["elapsed_s"]))
        if isinstance(rec_b.get("elapsed_s"), (int, float)):
            b_times.append(float(rec_b["elapsed_s"]))
        if isinstance(rec_a.get("elapsed_s"), (int, float)) and isinstance(rec_b.get("elapsed_s"), (int, float)):
            pair_times.append(float(rec_a["elapsed_s"]) + float(rec_b["elapsed_s"]))
        res.a_credits += _extract_credits_from_record(rec_a)
        res.b_credits += _extract_credits_from_record(rec_b)

        promise_text = _matching_promise_text(truth)
        promise_raw = _raw_map_from_hard(truth, source_label=f"promise-{cid}", verbatim_promise_line=True)
        p_reading = read_promise(
            text=promise_text,
            adapter_a=CallableAdapter(lambda pages, mode, lang, _m=promise_raw: _m, family="truth_a", model_id="mp-a"),
            adapter_b=CallableAdapter(lambda pages, mode, lang, _m=promise_raw: _m, family="truth_b", model_id="mp-b"),
            skip_models_on_retake=False,
        ).to_dict()

        raw_a_map = _raw_map_from_extracted(rec_a["facts"])
        raw_b_map = _raw_map_from_extracted(rec_b["facts"])
        c_reading = DocumentReaderPipeline(
            CallableAdapter(lambda pages, mode, lang, _m=raw_a_map: _m, family=fam_a, model_id=id_a),
            CallableAdapter(lambda pages, mode, lang, _m=raw_b_map: _m, family=fam_b, model_id=id_b),
            require_different_families=require_diff_fam,
            skip_models_on_retake=False,
        ).read(case_dir / "page_1.png", language_hint="ar").to_dict()

        docs = {
            "promise": {"language": p_reading["language_hint"], "text": ""},
            "contract": {"language": c_reading["language_hint"], "text": ""},
        }
        check_payload = check_readings(p_reading, c_reading, docs, invented=True)
        c_facts_by_name = {row["fact"]: row for row in check_payload["facts"]}
        warning_facts = {w["fact"] for w in check_payload["warnings"]}

        is_640 = case_type == "phone_photo_640"
        buckets_for_case = [res.by_slice[case_type], res.total, res.only_640 if is_640 else res.excl_640]
        if not is_640:
            buckets_for_case.append(res.held_out if cid in HARD_HELD_OUT_CASES else res.tuning)
        for bucket in buckets_for_case:
            bucket.cases += 1
        res.cases_scored += 1

        for fact_name in FACT_NAMES:
            truth_val = truth[fact_name]
            expected_outcome = "neither_mentions" if truth_val == "not stated" else "same"
            row = c_facts_by_name[fact_name]
            api_outcome = _classify_outcome(row)
            warned = fact_name in warning_facts
            contract_status = row["contract"]["status"]

            fact_buckets = [*buckets_for_case, res.by_fact[fact_name]]
            for bucket in fact_buckets:
                bucket.facts += 1
                if warned:
                    bucket.false_warnings += 1

            if api_outcome == expected_outcome:
                for bucket in fact_buckets:
                    bucket.correct += 1
            elif api_outcome == "cannot_verify":
                for bucket in fact_buckets:
                    bucket.cannot_verify += 1
            else:
                for bucket in fact_buckets:
                    if warned:
                        bucket.wrong_with_warning += 1
                    else:
                        bucket.wrong_without_warning += 1
                sum_a = _summarize_extracted_fact(rec_a["facts"].get(fact_name))
                sum_b = _summarize_extracted_fact(rec_b["facts"].get(fact_name))
                wrong = HardWrongCase(
                    setup=res.label,
                    case_id=cid,
                    case_type=case_type,
                    template=template,
                    fact=fact_name,
                    truth=truth_val,
                    reading_a=sum_a,
                    reading_b=sum_b,
                    reader_status=contract_status,
                    api_outcome=api_outcome,
                    warned=warned,
                    gate_step=_diagnose_gate_step(
                        truth_val=truth_val,
                        raw_a=sum_a,
                        raw_b=sum_b,
                        verified_status=contract_status,
                        api_outcome=api_outcome,
                        warned=warned,
                    ),
                )
                if not warned:
                    if is_640:
                        res.wrong_cases_640.append(wrong)
                    else:
                        res.wrong_cases_excl_640.append(wrong)

    if a_times:
        res.a_median_s = round(statistics.median(a_times), 3)
        res.a_max_s = round(max(a_times), 3)
    if b_times:
        res.b_median_s = round(statistics.median(b_times), 3)
        res.b_max_s = round(max(b_times), 3)
    if pair_times:
        res.pair_median_s = round(statistics.median(pair_times), 3)
        res.pair_max_s = round(max(pair_times), 3)
    return res


def print_hard_live_report(result: HardLivePairResult) -> bool:
    print(f"\n=== {result.label} ===")
    print(
        f"Models: A={result.model_a} ({result.company_a}) | B={result.model_b} ({result.company_b}) | "
        f"Cases scored: {result.cases_scored}/24"
    )
    if result.missing_cases:
        print(f"Missing cases: {', '.join(result.missing_cases)}")
    print(
        f"{'Split':<16} {'Cases':>5} {'Facts':>5} "
        f"{'Right':>13} {'CannotVerify':>14} {'WrongNoWarn':>13} {'WrongWarn':>9}"
    )
    for name, b in (
        ("Held out (even)", result.held_out),
        ("Tuning (odd)", result.tuning),
        ("Excl H21-H24", result.excl_640),
        ("H21-H24 (640px)", result.only_640),
        ("TOTAL (all 24)", result.total),
    ):
        print(
            f"{name:<16} {b.cases:>5} {b.facts:>5} "
            f"{b.correct:>5} ({b.pct(b.correct):>5.1f}%) "
            f"{b.cannot_verify:>5} ({b.pct(b.cannot_verify):>5.1f}%) "
            f"{b.wrong_without_warning:>5} ({b.pct(b.wrong_without_warning):>5.1f}%) "
            f"{b.wrong_with_warning:>9}"
        )
    print(
        f"Timing A: median={result.a_median_s:.2f}s max={result.a_max_s:.2f}s "
        f"failed={result.a_failed_calls} (retried={result.a_retried_errors}) credits={result.a_credits:.5f}"
    )
    print(
        f"Timing B: median={result.b_median_s:.2f}s max={result.b_max_s:.2f}s "
        f"failed={result.b_failed_calls} (retried={result.b_retried_errors}) credits={result.b_credits:.5f}"
    )
    print(
        f"Bars: wrong<=2% (excl H21-H24) -> {result.wrong_excl_640_pct:.2f}% "
        f"({'PASS' if result.passes_wrong_bar else 'FAIL'}) | "
        f"max doc<=35s -> {result.max_doc_s:.2f}s "
        f"({'PASS' if result.passes_time_bar else 'FAIL'})"
    )
    print(f"Wrong-without-warning (excl H21-H24): {len(result.wrong_cases_excl_640)}")
    for w in result.wrong_cases_excl_640:
        print(f"  - {w.case_id} [{w.case_type}/{w.template}] {w.fact}: truth={w.truth!r} A={w.reading_a!r} B={w.reading_b!r}")
    print(f"Wrong-without-warning (H21-H24): {len(result.wrong_cases_640)}")
    for w in result.wrong_cases_640:
        print(f"  - {w.case_id} [{w.case_type}/{w.template}] {w.fact}: truth={w.truth!r} A={w.reading_a!r} B={w.reading_b!r}")
    return result.passes_wrong_bar and result.passes_time_bar


def format_hard_live_markdown(results: list[HardLivePairResult]) -> str:
    lines = [
        "| Pair (A + B) | Split | Right | Cannot verify | Wrong no warn | Failed calls (A/B) | Median s (A/B) | Slowest s (A/B) | Credits (A+B) | Bars |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in results:
        for split_label, b in (("H01–H20", r.excl_640), ("H21–H24 (640px)", r.only_640)):
            bars = (
                f"{'PASS' if (r.passes_wrong_bar and r.passes_time_bar) else 'FAIL'} "
                f"(W:{'OK' if r.passes_wrong_bar else 'X'}, T:{'OK' if r.passes_time_bar else 'X'})"
                if split_label == "H01–H20"
                else "retake slice"
            )
            lines.append(
                f"| {r.label} | {split_label} | {b.correct}/{b.facts} ({b.pct(b.correct):.1f}%) | "
                f"{b.cannot_verify}/{b.facts} ({b.pct(b.cannot_verify):.1f}%) | "
                f"{b.wrong_without_warning}/{b.facts} ({b.pct(b.wrong_without_warning):.1f}%) | "
                f"{r.a_failed_calls}/{r.b_failed_calls} | "
                f"{r.a_median_s:.2f}/{r.b_median_s:.2f} | "
                f"{r.a_max_s:.2f}/{r.b_max_s:.2f} | "
                f"{r.total_credits:.5f} | {bars} |"
            )
    return "\n".join(lines)
