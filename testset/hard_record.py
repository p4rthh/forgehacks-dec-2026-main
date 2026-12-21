"""Resumable live recorder for the 24 hard contract cases in testset/hard/."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import statistics
import sys
import time
from typing import Any, Callable
import urllib.error

from PIL import Image, ImageOps

from reader.adapters import ModelAdapter
from reader.cli import _build_adapter
from reader.preprocess import PageImage, _prepare_model_image
from reader.schema import FACT_NAMES

HARD_DIR = Path(__file__).resolve().parent / "hard"
DEFAULT_HARD_OUT_DIR = HARD_DIR / "live_readings"

# Credits per 1M input / output tokens from issue #4.
ADAPTION_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "qwen3.5-397b": (0.55, 3.50),
    "glm-5.3-flash": (0.15, 0.50),
    "deepseek-v4.1-flash-1017": (0.30, 1.20),
}

MODEL_COMPANY: dict[str, str] = {
    "gemini-3.8-flash": "google",
    "gemini-3.5-flash-lite": "google",
    "qwen3.5-397b": "alibaba",
    "glm-5.3-flash": "zhipu",
    "deepseek-v4.1-flash-1017": "deepseek",
}

_RETRY_AFTER_RE = re.compile(r"retry[_ -]?after\s*[=:]\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_RETRY_AFTER_SECONDS_RE = re.compile(r"retry\s+after\s+(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)


@dataclass
class HardRecordSummary:
    run_dir: Path
    model_spec: str
    slot: str
    mode: str
    reasoning_effort: str | None
    succeeded: int = 0
    skipped: int = 0
    failed: int = 0
    stopped_budget: bool = False
    run_credits: float = 0.0
    total_dir_credits: float = 0.0
    median_s: float = 0.0
    max_s: float = 0.0


def run_slug(model_spec: str, slot: str, reasoning_effort: str | None = None) -> str:
    """Return a deterministic, filesystem-safe folder name for one recorded model run."""
    safe_model = re.sub(r"[^A-Za-z0-9._-]+", "_", model_spec.replace(":", "__"))
    effort = reasoning_effort if reasoning_effort is not None else "default"
    safe_effort = re.sub(r"[^A-Za-z0-9._-]+", "_", effort)
    return f"{slot}__{safe_model}__re-{safe_effort}"


def model_company(model_spec_or_id: str) -> str:
    """Return the provider company name for independence checks."""
    model_id = model_spec_or_id.split(":", 1)[1] if ":" in model_spec_or_id else model_spec_or_id
    if model_id in MODEL_COMPANY:
        return MODEL_COMPANY[model_id]
    lower = model_id.lower()
    if lower.startswith("gemini") or lower.startswith("gemma"):
        return "google"
    if lower.startswith("qwen"):
        return "alibaba"
    if lower.startswith("glm"):
        return "zhipu"
    if lower.startswith("deepseek"):
        return "deepseek"
    if lower.startswith("claude"):
        return "anthropic"
    if lower.startswith("gpt"):
        return "openai"
    return f"unknown:{model_id}"


def estimate_credits(model_id: str, usage: dict[str, Any] | None) -> float | None:
    """Estimate Adaption credits from OpenAI-style token usage and issue #4 pricing."""
    if not isinstance(usage, dict):
        return None
    pricing = ADAPTION_PRICING_PER_1M.get(model_id)
    if pricing is None:
        return None
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    if not isinstance(prompt_tokens, (int, float)) or not isinstance(completion_tokens, (int, float)):
        return None
    in_rate, out_rate = pricing
    return (float(prompt_tokens) * in_rate + float(completion_tokens) * out_rate) / 1_000_000.0


def extract_reported_credits(usage: dict[str, Any] | None) -> float | None:
    """Extract provider-reported cost/credits if present on the usage payload."""
    if not isinstance(usage, dict):
        return None
    for key in ("credits", "cost", "total_cost"):
        val = usage.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val)
    return None


def _record_credits(payload: dict[str, Any]) -> float:
    reported = payload.get("reported_credits")
    if isinstance(reported, (int, float)) and not isinstance(reported, bool):
        return float(reported)
    estimated = payload.get("estimated_credits")
    if isinstance(estimated, (int, float)) and not isinstance(estimated, bool):
        return float(estimated)
    return 0.0


def total_credits_in_dir(out_dir: Path) -> float:
    """Sum recorded credits across every completed JSON reading under out_dir."""
    if not out_dir.exists():
        return 0.0
    total = 0.0
    for path in out_dir.rglob("*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict) and "facts" in payload:
            total += _record_credits(payload)
    return total


def load_hard_case_pages(case_dir: Path) -> list[PageImage]:
    """Load page_*.png images for a hard case in numeric order using reader preprocessing."""
    page_paths = sorted(
        case_dir.glob("page_*.png"),
        key=lambda p: int(p.stem.split("_")[1]),
    )
    if not page_paths:
        raise FileNotFoundError(f"No page_*.png images found in {case_dir}")

    pages: list[PageImage] = []
    for idx, img_path in enumerate(page_paths, start=1):
        with Image.open(img_path) as raw_img:
            pil_img = ImageOps.exif_transpose(raw_img)
            png_bytes, out_w, out_h = _prepare_model_image(pil_img)
            pages.append(
                PageImage(
                    page_number=idx,
                    png_bytes=png_bytes,
                    width=out_w,
                    height=out_h,
                    original_width=pil_img.width,
                    original_height=pil_img.height,
                )
            )
    return pages


def _extract_retry_after_s(err_text: str, default_s: float = 65.0) -> float:
    for pattern in (_RETRY_AFTER_RE, _RETRY_AFTER_SECONDS_RE):
        match = pattern.search(err_text)
        if match:
            try:
                return max(1.0, float(match.group(1)))
            except ValueError:
                pass
    return default_s


def _is_rate_limit_error(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
        return True
    msg = str(exc)
    return "HTTP 429" in msg or "rate limit" in msg.lower() or "rate_limit_exceeded" in msg.lower()


def _is_transient_503_error(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError) and exc.code in (500, 502, 503, 504):
        return True
    msg = str(exc)
    return "HTTP Error 503" in msg or "503" in msg and "UNAVAILABLE" in msg.upper()


def _append_failure(failures_path: Path, entry: dict[str, Any]) -> None:
    failures_path.parent.mkdir(parents=True, exist_ok=True)
    with failures_path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    tmp_path.replace(path)


def load_hard_run_records(run_dir: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Load completed case records and failure log entries for one recorded hard-set run."""
    if not run_dir.exists():
        raise FileNotFoundError(f"Hard run directory not found: {run_dir}")
    records: dict[str, dict[str, Any]] = {}
    for path in sorted(run_dir.glob("H*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        cid = str(payload.get("case_id") or path.stem)
        records[cid] = payload

    failures: list[dict[str, Any]] = []
    failures_path = run_dir / "failures.jsonl"
    if failures_path.exists():
        for raw_line in failures_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                failures.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records, failures


def record_hard_slot(
    *,
    slot: str,
    model_spec: str,
    hard_dir: Path = HARD_DIR,
    out_dir: Path = DEFAULT_HARD_OUT_DIR,
    reasoning_effort: str | None = None,
    cases: list[str] | None = None,
    min_interval_s: float = 20.0,
    max_429_retries: int = 3,
    max_503_retries: int = 0,
    retry_503_wait_s: float = 15.0,
    max_credits: float = 50.0,
    timeout_s: float = 60.0,
    adapter: ModelAdapter | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
    page_loader: Callable[[Path], list[PageImage]] = load_hard_case_pages,
) -> HardRecordSummary:
    """Record live model readings for hard cases H01..H24 with resume, pacing, and credit cap."""
    if slot not in {"reading_a", "reading_b"}:
        raise ValueError(f"slot must be 'reading_a' or 'reading_b', got {slot!r}")

    mode = "direct_original" if slot == "reading_a" else "via_english"
    truth_map = json.loads((hard_dir / "truth.json").read_text(encoding="utf-8"))
    all_case_ids = sorted(truth_map.keys())
    if cases:
        wanted = [c.strip().upper() for c in cases if c.strip()]
        unknown = [c for c in wanted if c not in truth_map]
        if unknown:
            raise ValueError(f"Unknown hard case IDs: {unknown}")
        case_ids = wanted
    else:
        case_ids = all_case_ids

    if adapter is None:
        adapter = _build_adapter(model_spec, reasoning_effort=reasoning_effort)
        if hasattr(adapter, "timeout_s"):
            setattr(adapter, "timeout_s", timeout_s)

    effective_effort = reasoning_effort if adapter.family == "adaption" else None
    run_dir = out_dir / run_slug(model_spec, slot, effective_effort)
    run_dir.mkdir(parents=True, exist_ok=True)
    failures_path = run_dir / "failures.jsonl"

    summary = HardRecordSummary(
        run_dir=run_dir,
        model_spec=model_spec,
        slot=slot,
        mode=mode,
        reasoning_effort=effective_effort,
    )

    elapsed_list: list[float] = []
    last_call_ts: float | None = None

    for cid in case_ids:
        target_path = run_dir / f"{cid}.json"
        if target_path.exists():
            existing = json.loads(target_path.read_text(encoding="utf-8"))
            summary.skipped += 1
            if isinstance(existing.get("elapsed_s"), (int, float)):
                elapsed_list.append(float(existing["elapsed_s"]))
            summary.run_credits += _record_credits(existing)
            continue

        running_total = total_credits_in_dir(out_dir)
        if running_total >= max_credits:
            summary.stopped_budget = True
            summary.total_dir_credits = running_total
            print(
                f"STOPPED: total credits ({running_total:.4f}) reached --max-credits ({max_credits:.2f}).",
                flush=True,
            )
            break

        pages = page_loader(hard_dir / "cases" / cid)
        attempt_429 = 0
        attempt_503 = 0

        while True:
            if last_call_ts is not None and min_interval_s > 0:
                gap = clock_fn() - last_call_ts
                if gap < min_interval_s:
                    wait_s = min_interval_s - gap
                    print(f"  pacing sleep {wait_s:.1f}s before {cid}...", flush=True)
                    sleep_fn(wait_s)

            t0 = time.perf_counter()
            last_call_ts = clock_fn()
            try:
                extracted = adapter.read_document(pages=pages, mode=mode, language_hint="ar")
                wall_s = round(time.perf_counter() - t0, 3)
                meta = getattr(adapter, "last_call_meta", None) or {}
                elapsed_s = float(meta.get("elapsed_s", wall_s))
                usage = meta.get("usage")
                est_credits = estimate_credits(adapter.model_id, usage)
                rep_credits = extract_reported_credits(usage)
                payload: dict[str, Any] = {
                    "case_id": cid,
                    "model": f"{adapter.family}:{adapter.model_id}",
                    "slot": slot,
                    "mode": mode,
                    "reasoning_effort": effective_effort,
                    "page_count": len(pages),
                    "elapsed_s": round(elapsed_s, 3),
                    "wall_s": wall_s,
                    "finish_reason": meta.get("finish_reason"),
                    "usage": usage,
                    "estimated_credits": round(est_credits, 8) if est_credits is not None else None,
                    "reported_credits": round(rep_credits, 8) if rep_credits is not None else None,
                    "facts": {name: asdict(extracted[name]) for name in FACT_NAMES},
                    "recorded_at": datetime.now(timezone.utc).isoformat(),
                }
                _atomic_write_json(target_path, payload)
                summary.succeeded += 1
                elapsed_list.append(payload["elapsed_s"])
                call_credits = _record_credits(payload)
                summary.run_credits += call_credits
                reasoning_toks = None
                if isinstance(usage, dict):
                    details = usage.get("completion_tokens_details")
                    if isinstance(details, dict):
                        reasoning_toks = details.get("reasoning_tokens")
                print(
                    f"SAVED {cid} [{slot} {model_spec} re={effective_effort or 'default'}] "
                    f"{len(pages)}p {payload['elapsed_s']:.2f}s credits={call_credits:.5f} "
                    f"usage={usage.get('prompt_tokens') if isinstance(usage, dict) else '?'}/"
                    f"{usage.get('completion_tokens') if isinstance(usage, dict) else '?'}"
                    f"{f' (reason={reasoning_toks})' if reasoning_toks is not None else ''}",
                    flush=True,
                )
                break
            except Exception as exc:
                wall_s = round(time.perf_counter() - t0, 3)
                err_msg = str(exc)[:400]
                is_429 = _is_rate_limit_error(exc)
                is_503 = _is_transient_503_error(exc)
                http_status = exc.code if isinstance(exc, urllib.error.HTTPError) else (429 if is_429 else (503 if is_503 else None))
                will_retry = (is_429 and attempt_429 < max_429_retries) or (is_503 and attempt_503 < max_503_retries)
                _append_failure(
                    failures_path,
                    {
                        "case_id": cid,
                        "model": f"{adapter.family}:{adapter.model_id}",
                        "slot": slot,
                        "mode": mode,
                        "reasoning_effort": effective_effort,
                        "elapsed_s": wall_s,
                        "http_status": http_status,
                        "error_type": type(exc).__name__,
                        "error": err_msg,
                        "will_retry": will_retry,
                        "ts": datetime.now(timezone.utc).isoformat(),
                    },
                )
                if is_429 and attempt_429 < max_429_retries:
                    attempt_429 += 1
                    wait_s = _extract_retry_after_s(err_msg, default_s=65.0)
                    print(
                        f"429 {cid} (retry {attempt_429}/{max_429_retries}) — sleeping {wait_s:.1f}s: {err_msg}",
                        flush=True,
                    )
                    sleep_fn(wait_s)
                    continue
                if is_503 and attempt_503 < max_503_retries:
                    attempt_503 += 1
                    print(
                        f"503 {cid} (retry {attempt_503}/{max_503_retries}) — sleeping {retry_503_wait_s:.1f}s: {err_msg}",
                        flush=True,
                    )
                    sleep_fn(retry_503_wait_s)
                    continue

                summary.failed += 1
                print(f"FAILED {cid} [{slot} {model_spec}] {wall_s:.2f}s {type(exc).__name__}: {err_msg}", flush=True)
                break

    summary.total_dir_credits = total_credits_in_dir(out_dir)
    if elapsed_list:
        summary.median_s = round(statistics.median(elapsed_list), 3)
        summary.max_s = round(max(elapsed_list), 3)
    print(
        f"SUMMARY {run_dir.name}: saved={summary.succeeded} skipped={summary.skipped} failed={summary.failed} "
        f"median={summary.median_s:.2f}s max={summary.max_s:.2f}s "
        f"run_credits={summary.run_credits:.5f} total_dir_credits={summary.total_dir_credits:.5f}",
        flush=True,
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record resumable live readings for testset/hard (H01..H24).")
    parser.add_argument("--slot", required=True, choices=["reading_a", "reading_b"])
    parser.add_argument("--model", required=True, help="Adapter spec (<provider>:<model_id>).")
    parser.add_argument("--reasoning-effort", default=None, help="Forwarded to Adaption adapters (e.g. 'none').")
    parser.add_argument("--cases", default=None, help="Comma-separated case IDs (e.g. H01,H05,H17).")
    parser.add_argument("--hard-dir", type=Path, default=HARD_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_HARD_OUT_DIR)
    parser.add_argument("--min-interval-s", type=float, default=20.0, help="Minimum seconds between calls.")
    parser.add_argument("--max-429-retries", type=int, default=3)
    parser.add_argument("--max-503-retries", type=int, default=0)
    parser.add_argument("--retry-503-wait-s", type=float, default=15.0)
    parser.add_argument("--max-credits", type=float, default=50.0)
    parser.add_argument("--timeout-s", type=float, default=60.0)
    args = parser.parse_args(argv)

    case_list = [c.strip() for c in args.cases.split(",") if c.strip()] if args.cases else None
    summary = record_hard_slot(
        slot=args.slot,
        model_spec=args.model,
        hard_dir=args.hard_dir,
        out_dir=args.out_dir,
        reasoning_effort=args.reasoning_effort,
        cases=case_list,
        min_interval_s=args.min_interval_s,
        max_429_retries=args.max_429_retries,
        max_503_retries=args.max_503_retries,
        retry_503_wait_s=args.retry_503_wait_s,
        max_credits=args.max_credits,
        timeout_s=args.timeout_s,
    )
    if summary.stopped_budget:
        return 2
    return 0 if summary.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
