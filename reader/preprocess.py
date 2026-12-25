"""PDF and image loading plus fast offline retake quality checks (no model calls)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import io
import math
import os
from pathlib import Path
import re
from typing import Iterable, Iterator

import pymupdf
from PIL import Image, ImageChops, ImageFilter, ImageOps

from reader.schema import QualityIssue, QualityReport

MIN_LONG_SIDE_PX = 900
UPSCALE_THRESHOLD_PX = 1400
DEFAULT_PDF_DPI = 200
# The most one drawn page, and all drawn pages of a PDF together, may hold.
MAX_PAGE_PIXELS = 20_000_000
MAX_PDF_PIXELS = 4 * MAX_PAGE_PIXELS
# The longest side a JPEG can hold, and the shortest one a shrunk page may end with.
MAX_SIDE_PIXELS = 65_000
MIN_SHRUNK_SIDE_PIXELS = 100
SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}

# How a page is given to the model, in this one setting: "png" (lossless, the default),
# or "jpeg:<quality>" or "jpeg:<quality>:<longest side in pixels>". Adding "+ultra_high" asks
# Gemini to look at each picture with twice its usual detail (2,240 tokens, not 1,120).
MODEL_IMAGE_ENV = "SAMEDEAL_MODEL_IMAGE"
# A grainy scanned page is about 2.6 MB as PNG and 0.7 MB as JPEG. Above this many pages, PNG
# pages would pass what one model request may hold, so the default sends them as JPEG.
MAX_PNG_PAGES = 4
LONG_DOCUMENT_IMAGE = "jpeg:90"

_LAPLACIAN_KERNEL = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)
_SIGNATURE_RE = re.compile(r"توقيع|signature|signed\s+by|الطرف\s+الأول.*الطرف\s+الثاني", re.IGNORECASE | re.DOTALL)
_CONTINUATION_RE = re.compile(
    r"(?:\bpage\s+1\s+of\s+[2-9]\b|(?:\b(?:page|pg|p\.)\s*|صفحة\s*)1\s*/\s*[2-9](?!\s*/)|(?m:^\s*1\s*/\s*[2-9]\s*$)|صفحة\s*[١1]\s*من\s*[٢-٩2-9]|يتبع)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class PageImage:
    """Normalized page representation passed to vision/text model adapters."""

    page_number: int
    png_bytes: bytes
    width: int
    height: int
    original_width: int = 0
    original_height: int = 0
    text: str | None = None
    # A PDF page's own text, for plain code only; unlike `text` it is never sent to a model.
    layer_text: str | None = None
    # What png_bytes holds: a PNG unless the model image setting says JPEG.
    mime_type: str = "image/png"
    # Set when the model image setting asks for more detail than the provider's default.
    ultra_high: bool = False


def _hist_quantile(hist: list[int], q: float, *, lo: int = 0, hi: int = 256) -> float:
    total = sum(hist[lo:hi])
    if total <= 0:
        return 0.0
    target = max(1, min(total, int(round(q * (total - 1))) + 1))
    acc = 0
    for val in range(lo, hi):
        acc += hist[val]
        if acc >= target:
            return float(val)
    return float(hi - 1)


def _lap_hist_quantile(lap_hist: list[int], q: float) -> float:
    """Exact quantile of |laplacian - 128| from a 256-bin histogram centered at 128."""
    total = sum(lap_hist)
    if total <= 0:
        return 0.0
    target = max(1, min(total, int(round(q * (total - 1))) + 1))
    acc = lap_hist[128]
    if acc >= target:
        return 0.0
    for d in range(1, 129):
        if 128 - d >= 0:
            acc += lap_hist[128 - d]
        if 128 + d < 256:
            acc += lap_hist[128 + d]
        if acc >= target:
            return float(d)
    return 128.0


def _prepare_analysis_gray(image: Image.Image) -> Image.Image:
    gray = image.convert("L")
    w, h = gray.size
    max_dim = max(w, h)
    if max_dim > 1600:
        scale = 1600.0 / max_dim
        return gray.resize(
            (max(32, int(round(w * scale))), max(32, int(round(h * scale)))),
            Image.Resampling.BILINEAR,
        )
    return gray


def _find_paper_bbox(thumb: Image.Image) -> tuple[int, int, int, int] | None:
    """Locate the bright document sheet bounds inside desk or phone viewer frames."""
    w, h = thumb.size
    cw = min(240, w)
    ch = max(16, int(round(h * (cw / w))))
    small = thumb.resize((cw, ch), Image.Resampling.BILINEAR)
    px = list(small.get_flattened_data())

    bright_count = sum(1 for v in px if v >= 145)
    if bright_count < 0.08 * len(px):
        # Dark-mode UI screenshot or solid dark frame without a bright paper sheet.
        return None

    row_hits = [
        y
        for y in range(ch)
        if sum(1 for x in range(cw) if px[y * cw + x] >= 145) >= max(4, int(0.08 * cw))
    ]
    col_hits = [
        x
        for x in range(cw)
        if sum(1 for y in range(ch) if px[y * cw + x] >= 145) >= max(4, int(0.08 * ch))
    ]
    if not row_hits or not col_hits:
        return None

    x0 = max(0, int(col_hits[0] * (w / cw)))
    x1 = min(w, int((col_hits[-1] + 1) * (w / cw)))
    y0 = max(0, int(row_hits[0] * (h / ch)))
    y1 = min(h, int((row_hits[-1] + 1) * (h / ch)))
    if (x1 - x0) < 64 or (y1 - y0) < 64:
        return None
    return (x0, y0, x1, y1)


def _interior_crop(thumb: Image.Image, paper_bbox: tuple[int, int, int, int] | None) -> Image.Image:
    """Crop cleanly inside document edges so viewer paste seams never skew blur metrics."""
    w, h = thumb.size
    if paper_bbox is not None:
        x0, y0, x1, y1 = paper_bbox
    else:
        x0, y0, x1, y1 = 0, 0, w, h
    pw, ph = x1 - x0, y1 - y0
    inset = max(24, int(round(0.04 * min(pw, ph))))
    if pw <= inset * 2 + 32 or ph <= inset * 2 + 32:
        inset = max(8, min(pw, ph) // 8)
    return thumb.crop((x0 + inset, y0 + inset, x1 - inset, y1 - inset))


def _detect_blurry(
    thumb: Image.Image,
    paper_bbox: tuple[int, int, int, int] | None,
) -> tuple[bool, dict[str, object]]:
    """Measure interior edge sharpness via histogram quantiles (immune to border paste seams)."""
    interior = _interior_crop(thumb, paper_bbox)
    hist = interior.histogram()
    p02 = _hist_quantile(hist, 0.02)
    p95 = _hist_quantile(hist, 0.95)
    p995 = _hist_quantile(hist, 0.995)
    contrast_range = max(p95 - p02, p995 - p02)
    if contrast_range < 25.0:
        return False, {"reason": "blurry", "sharpness_ratio": 1.0, "contrast_range": round(contrast_range, 1)}

    lap = interior.filter(_LAPLACIAN_KERNEL)
    # Trim 2px filter border artifact from the crop.
    lw, lh = lap.size
    if lw > 8 and lh > 8:
        lap = lap.crop((2, 2, lw - 2, lh - 2))
    lhist = lap.histogram()
    p99_lap = _lap_hist_quantile(lhist, 0.99)
    p995_lap = _lap_hist_quantile(lhist, 0.995)
    sharpness_ratio = p995_lap / max(1.0, contrast_range)
    is_blurry = sharpness_ratio < 0.36 and p995_lap < 85.0
    return is_blurry, {
        "reason": "blurry",
        "p99_lap": round(p99_lap, 1),
        "p995_lap": round(p995_lap, 1),
        "contrast_range": round(contrast_range, 1),
        "sharpness_ratio": round(sharpness_ratio, 3),
    }


def _detect_too_dark(
    thumb: Image.Image,
    full_hist: list[int],
    paper_bbox: tuple[int, int, int, int] | None,
) -> tuple[bool, dict[str, object]]:
    med = _hist_quantile(full_hist, 0.50)
    p90 = _hist_quantile(full_hist, 0.90)
    p99 = _hist_quantile(full_hist, 0.99)

    # Crisp dark-mode UI screenshots have dark backgrounds with bright, sharp foreground text.
    if paper_bbox is None and p99 >= 175.0:
        interior = _interior_crop(thumb, None)
        lap = interior.filter(_LAPLACIAN_KERNEL)
        if _lap_hist_quantile(lap.histogram(), 0.995) >= 65.0:
            return False, {
                "reason": "too_dark",
                "median_luma": round(med, 1),
                "p90_luma": round(p90, 1),
                "dark_ui_exempt": True,
            }

    is_dark = (med < 95.0 and p90 < 145.0) or p90 < 125.0
    return is_dark, {"reason": "too_dark", "median_luma": round(med, 1), "p90_luma": round(p90, 1)}


def _detect_glare(
    thumb: Image.Image,
    paper_bbox: tuple[int, int, int, int] | None,
) -> tuple[bool, dict[str, object]]:
    """Detect localized flash glare hotspots inside bright paper regions without flagging clean white sheets."""
    region = thumb.crop(paper_bbox) if paper_bbox is not None else thumb
    hist = region.histogram()
    page_total = sum(hist[140:256])
    if page_total <= 0:
        return False, {"reason": "glare", "clipped_in_page": 0.0}

    page_p25 = _hist_quantile(hist, 0.25, lo=140, hi=256)
    page_med = _hist_quantile(hist, 0.50, lo=140, hi=256)
    page_p75 = _hist_quantile(hist, 0.75, lo=140, hi=256)
    clipped_in_page = sum(hist[250:256]) / page_total

    # Localized glare (2%..28%) on ambient paper (p25 <= 245, p75 <= 246), OR large flash blowout
    # (>28%..72%) when surrounding bulk sheet is clearly darker than white UI cards (p25 <= 228).
    localized_glare = page_p25 <= 245.0 and page_p75 <= 246.0 and 0.020 <= clipped_in_page <= 0.28
    large_glare_blowout = (
        page_p25 <= 228.0
        and 0.28 < clipped_in_page <= 0.72
        and (page_med <= 230.0 or clipped_in_page >= 0.40)
    )
    has_glare = localized_glare or large_glare_blowout
    return has_glare, {
        "reason": "glare",
        "page_p25_luma": round(page_p25, 1),
        "page_median_luma": round(page_med, 1),
        "page_p75_luma": round(page_p75, 1),
        "clipped_in_page": round(clipped_in_page, 4),
    }


def _scanline_cut_ratio(
    lines: list[list[int]],
    *,
    band: int,
) -> tuple[float, float]:
    """Check outer `band` pixels inside each scanline's bright paper contour for cropped ink."""
    start_ink = 0
    start_total = 0
    end_ink = 0
    end_total = 0
    run_min = 6

    parsed: list[tuple[int, int, int, float] | None] = []
    paper_refs: list[float] = []
    raw_bounds: list[tuple[int, list[int], int, int, float] | None] = []
    start_desk: list[int] = []
    end_desk: list[int] = []

    def _find_bounds(line: list[int], thresh: int) -> tuple[int, int]:
        n = len(line)
        lo = -1
        consec = 0
        for i, v in enumerate(line):
            consec = consec + 1 if v >= thresh else 0
            if consec >= run_min:
                lo = i - run_min + 1
                break
        if lo < 0:
            return -1, -1
        hi = -1
        consec = 0
        for i in range(n - 1, -1, -1):
            consec = consec + 1 if line[i] >= thresh else 0
            if consec >= run_min:
                hi = i + run_min - 1
                break
        return lo, hi

    for idx, line in enumerate(lines):
        n = len(line)
        if n <= band * 2 + 12:
            raw_bounds.append(None)
            continue
        # Find outer bright-sheet bounds at 145 first. Tighten to (paper_ref - 35) only when a
        # consistent flat uniform light-desk border exists across scanlines, so uneven lighting
        # on tilted phone photos doesn't stop mid-page and mistake interior text for a cut-off edge.
        bright_vals = sorted(v for v in line[::4] if v >= 145)
        if len(bright_vals) < max(4, (n // 4) // 10):
            raw_bounds.append(None)
            continue
        paper_ref = float(bright_vals[min(len(bright_vals) - 1, int(0.85 * len(bright_vals)))])
        ink_thresh = min(140.0, paper_ref - 60.0)

        s, e = _find_bounds(line, 145)
        if s < 0 or e - s <= band * 2 + 12:
            raw_bounds.append(None)
            continue

        strict_thresh = max(145, int(paper_ref - 35))
        if strict_thresh > 145:
            ss, ee = _find_bounds(line, strict_thresh)
            if ss >= 0 and ee - ss > band * 2 + 12:
                if ss > s:
                    prefix = line[s:ss]
                    if min(prefix) >= ink_thresh and (max(prefix) - min(prefix)) <= 25:
                        start_desk.append(ss)
                if ee < e:
                    suffix = line[ee + 1 : e + 1]
                    if min(suffix) >= ink_thresh and (max(suffix) - min(suffix)) <= 25:
                        end_desk.append(ee)

        raw_bounds.append((idx, line, s, e, ink_thresh))
        paper_refs.append(paper_ref)

    def _consistent_desk_edge(candidates: list[int]) -> int | None:
        if len(candidates) < max(4, len(lines) // 4):
            return None
        mid = sorted(candidates)[len(candidates) // 2]
        inliers = sum(1 for val in candidates if abs(val - mid) <= 6)
        return mid if inliers >= int(0.6 * len(candidates)) else None

    tight_s = _consistent_desk_edge(start_desk)
    tight_e = _consistent_desk_edge(end_desk)

    for item in raw_bounds:
        if item is None:
            parsed.append(None)
            continue
        idx, line, s, e, ink_thresh = item
        if tight_s is not None and tight_s > s:
            s = tight_s
        if tight_e is not None and tight_e < e:
            e = tight_e
        if e - s <= band * 2 + 12:
            parsed.append(None)
            continue
        parsed.append((idx, s, e, ink_thresh))

        s_slice = line[s : min(e + 1, s + band)]
        e_slice = line[max(s, e - band + 1) : e + 1]
        start_ink += sum(1 for v in s_slice if v < ink_thresh)
        start_total += len(s_slice)
        end_ink += sum(1 for v in e_slice if v < ink_thresh)
        end_total += len(e_slice)

    # Catch dark rules/bars that touch a cropped sheet edge: either a thin bracketed rule (gap <= 3)
    # or a wider dark bar on a scanline that still shows bright paper (>= 2 samples) on axis-aligned pages.
    valid = [p for p in parsed if p is not None]
    if len(valid) >= 4:
        global_ink_thresh = min(140.0, sorted(paper_refs)[len(paper_refs) // 2] - 60.0)
        mid_valid = valid[len(valid) // 4 : (3 * len(valid)) // 4] or valid
        med_s = sorted(p[1] for p in mid_valid)[len(mid_valid) // 2]
        med_e = sorted(p[2] for p in mid_valid)[len(mid_valid) // 2]
        axis_aligned = (max(p[1] for p in mid_valid) - min(p[1] for p in mid_valid)) <= 8 and (
            max(p[2] for p in mid_valid) - min(p[2] for p in mid_valid)
        ) <= 8
        valid_pos = 0
        first_idx, last_idx = valid[0][0], valid[-1][0]
        for idx, p in enumerate(parsed):
            while valid_pos + 1 < len(valid) and valid[valid_pos + 1][0] < idx:
                valid_pos += 1
            if p is not None or not axis_aligned:
                continue
            line = lines[idx]
            has_bright_margin = sum(1 for v in line[::4] if v >= 145) >= 2
            thin_bracketed_rule = (
                first_idx < idx < last_idx and (valid[valid_pos + 1][0] - valid[valid_pos][0]) <= 3
            )
            if not has_bright_margin and not thin_bracketed_rule:
                continue
            if med_e - med_s <= band * 2 + 12:
                continue
            s_slice = line[med_s : min(med_e + 1, med_s + band)]
            e_slice = line[max(med_s, med_e - band + 1) : med_e + 1]
            start_ink += sum(1 for v in s_slice if v < global_ink_thresh)
            start_total += len(s_slice)
            end_ink += sum(1 for v in e_slice if v < global_ink_thresh)
            end_total += len(e_slice)

    r_start = (start_ink / start_total) if start_total else 0.0
    r_end = (end_ink / end_total) if end_total else 0.0
    return r_start, r_end


def _detect_cut_off(
    thumb: Image.Image,
    paper_bbox: tuple[int, int, int, int] | None,
) -> tuple[bool, dict[str, object]]:
    """Follow each scanline's bright paper edge so tilted or dark-framed cropped pages are caught."""
    if paper_bbox is None:
        return False, {"reason": "cut_off", "cut_edges": [], "edge_ink_ratios": {}}

    w, h = thumb.size
    x0, y0, x1, y1 = paper_bbox
    # Pad slightly so edge contour starts cleanly at the paper border.
    px0, py0 = max(0, x0 - 4), max(0, y0 - 4)
    px1, py1 = min(w, x1 + 4), min(h, y1 + 4)
    crop = thumb.crop((px0, py0, px1, py1))
    cw, ch = crop.size
    raw = list(crop.get_flattened_data())
    band = max(8, min(14, int(round(0.014 * min(cw, ch)))))

    step_y = max(1, ch // 260)
    rows = [raw[y * cw : (y + 1) * cw] for y in range(0, ch, step_y)]
    step_x = max(1, cw // 260)
    cols = [[raw[y * cw + x] for y in range(ch)] for x in range(0, cw, step_x)]

    left_r, right_r = _scanline_cut_ratio(rows, band=band)
    top_r, bot_r = _scanline_cut_ratio(cols, band=band)

    ratios = {
        "left": round(left_r, 4),
        "right": round(right_r, 4),
        "top": round(top_r, 4),
        "bottom": round(bot_r, 4),
    }
    cut_edges = [side for side, val in ratios.items() if val >= 0.010]
    return len(cut_edges) > 0, {
        "reason": "cut_off",
        "cut_edges": cut_edges,
        "edge_ink_ratios": ratios,
    }


def _is_sideways_text(region: Image.Image) -> bool:
    """Return True if document text lines run vertically (90deg-rotated page without EXIF tag)."""
    small = region.resize((240, 240), Image.Resampling.BILINEAR)
    px = list(small.get_flattened_data())
    row_c = [sum(1 for x in range(20, 220) if px[y * 240 + x] < 160) / 200.0 for y in range(20, 220)]
    col_c = [sum(1 for y in range(20, 220) if px[y * 240 + x] < 160) / 200.0 for x in range(20, 220)]
    row_mean = sum(row_c) / len(row_c)
    col_mean = sum(col_c) / len(col_c)
    row_var = sum((v - row_mean) ** 2 for v in row_c) / len(row_c)
    col_var = sum((v - col_mean) ** 2 for v in col_c) / len(col_c)
    return col_var > row_var * 1.3


def _has_middle_gutter(region: Image.Image) -> bool:
    """Detect whether a wide/tall region contains two side-by-side or vertically stacked pages."""
    rw, rh = region.size
    aspect = rw / max(1, rh)
    if aspect >= 1.75 or aspect <= 0.57:
        return True

    cw = min(280, rw)
    ch = max(32, int(round(rh * (cw / rw))))
    small = region.resize((cw, ch), Image.Resampling.BILINEAR)
    px = list(small.get_flattened_data())

    # Horizontal spread: require an actual contiguous shaded desk/shadow seam (< 210), including tilted spreads.
    if aspect >= 1.15:
        x_lo, x_hi = int(cw * 0.30), int(cw * 0.70)
        y_lo, y_hi = int(ch * 0.08), int(ch * 0.92)
        y_span = max(1, y_hi - y_lo)
        # Check upright contiguous seams (>= 3 contiguous dark columns, ignoring thin vertical text strokes).
        min_gutter = max(3, int(0.012 * cw))
        consec_cols = 0
        for x in range(x_lo, x_hi):
            desk_count = sum(1 for y in range(y_lo, y_hi) if px[y * cw + x] < 210)
            if desk_count >= int(0.70 * y_span):
                consec_cols += 1
                if consec_cols >= min_gutter:
                    return True
            else:
                consec_cols = 0

        # Check tilted gutters (up to +/-22 deg) as a 3px-wide shaded seam across the center band.
        y_mid = ch * 0.5
        for deg in range(-22, 23, 2):
            if deg == 0:
                continue
            slope = math.tan(math.radians(deg))
            for x_mid in range(x_lo, x_hi - 2, 2):
                hits = 0
                cnt = 0
                for y in range(y_lo, y_hi):
                    x = int(round(x_mid + (y - y_mid) * slope))
                    if 0 <= x < cw - 2:
                        cnt += 1
                        row_off = y * cw + x
                        if px[row_off] < 210 and px[row_off + 1] < 210 and px[row_off + 2] < 210:
                            hits += 1
                if cnt > 0 and hits >= int(0.70 * cnt):
                    return True

    # Vertical spread: horizontal contiguous desk/shadow seam spanning edge-to-edge across the middle.
    if aspect <= 0.87:
        y_lo, y_hi = int(ch * 0.32), int(ch * 0.68)
        min_gutter_rows = max(3, int(0.012 * ch))
        consec_rows = 0
        for y in range(y_lo, y_hi):
            desk_count = sum(1 for x in range(cw) if px[y * cw + x] < 210)
            if desk_count >= int(0.90 * cw):
                consec_rows += 1
                if consec_rows >= min_gutter_rows:
                    return True
            else:
                consec_rows = 0

    return False


def _single_page_dense_continuation(page_img: Image.Image) -> tuple[bool, dict[str, float]]:
    """Return True if a portrait sheet has continuous dense text from upper half through bottom with no closing gap."""
    pw, ph = page_img.size
    sw = 240
    sh = max(60, int(round(ph * (sw / max(1, pw)))))
    small = page_img.resize((sw, sh), Image.Resampling.BILINEAR)
    px = list(small.get_flattened_data())
    page_paper = sorted(v for v in px if v >= 145)
    if not page_paper:
        return False, {"upper_ink": 0.0, "midlow_ink": 0.0, "bottom_ink": 0.0}
    page_pref = float(page_paper[min(len(page_paper) - 1, int(0.85 * len(page_paper)))])
    global_ink_thresh = min(160.0, page_pref - 45.0)

    x0, x1 = int(sw * 0.08), int(sw * 0.92)
    row_inks: list[float] = []
    for y in range(sh):
        row = px[y * sw + x0 : y * sw + x1]
        paper_cand = [v for v in row if v >= 145]
        # Require either paper margins/background OR strong dark ink inside a bright sheet (handles full-width rules).
        if not paper_cand and len(page_paper) < 0.3 * len(px):
            row_inks.append(0.0)
            continue
        if len(paper_cand) >= max(4, int(len(row) * 0.25)):
            paper_cand.sort()
            pref = float(paper_cand[min(len(paper_cand) - 1, int(0.85 * len(paper_cand)))])
            ink_t = min(160.0, pref - 45.0)
        else:
            ink_t = global_ink_thresh
        row_inks.append(sum(1 for v in row if v < ink_t) / max(1, len(row)))

    def band_mean(f0: float, f1: float) -> float:
        y0, y1 = int(sh * f0), int(sh * f1)
        seg = row_inks[y0:y1]
        return (sum(seg) / len(seg)) if seg else 0.0

    upper = band_mean(0.18, 0.48)
    midlow = band_mean(0.55, 0.78)
    bottom = band_mean(0.80, 0.93)

    # Check if a quiet whitespace gap (>= 6% of page height) separates upper clauses from bottom signatures/footer.
    win = max(4, int(round(sh * 0.06)))
    sep_lo, sep_hi = int(sh * 0.50), int(sh * 0.84)
    has_footer_gap = False
    for y in range(sep_lo, max(sep_lo + 1, sep_hi - win + 1)):
        if (sum(row_inks[y : y + win]) / win) < 0.004:
            has_footer_gap = True
            break

    # Sparse footer/signature gap exempts a 1-page sheet only when bottom markings are light (< 0.12), not dense text.
    is_missing = upper >= 0.016 and midlow >= 0.016 and bottom >= 0.016 and (not has_footer_gap or bottom >= 0.12)
    return is_missing, {
        "upper_ink": round(upper, 4),
        "midlow_ink": round(midlow, 4),
        "bottom_ink": round(bottom, 4),
    }


# The check below works on a copy this large: small text strokes survive, and it stays quick.
FINISH_CHECK_SIDE_PX = 1000
# A page whose text is less than this many times as tall as it is wide does not fill a page.
FULL_PAGE_TEXT_ASPECT = 1.2
# A blank band this tall, as a share of the text width, sets a closing block apart.
CLOSING_GAP = 0.07


def _ink_and_paper(gray: Image.Image) -> tuple[Image.Image, Image.Image]:
    """Two masks: the ink, and the bright surface it is on.

    Ink is whatever is clearly darker than what surrounds it: text and drawn lines. A desk, a
    shadow and the edge of the paper are wide and even, so they are not, which a fixed darkness
    limit cannot say.
    """
    scale = FINISH_CHECK_SIDE_PX / max(gray.size)
    if scale < 1:
        gray = gray.resize((max(1, round(gray.width * scale)), max(1, round(gray.height * scale))), Image.Resampling.BOX)
    surrounding = gray.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    depth = ImageChops.subtract(surrounding, gray)
    ink = ImageChops.subtract(depth, surrounding.point(lambda v: round(0.18 * v))).point(lambda v: 255 if v else 0)
    paper_level = _hist_quantile(gray.histogram(), 0.85, lo=145, hi=256)
    cells = (max(1, gray.width // 20), max(1, gray.height // 20))

    def bright_cells(source: Image.Image, share: float) -> Image.Image:
        return source.resize(cells, Image.Resampling.BOX).point(lambda v: 255 if v >= share * paper_level else 0)

    # Paper: bright between its letters, and not merely speckled bright like woven cloth.
    # One cell is then shaved off all round, so the paper's own edge is not read as a line.
    paper = ImageChops.multiply(bright_cells(surrounding, 0.6), bright_cells(gray, 0.45))
    paper = ImageOps.expand(paper, 1, 0).filter(ImageFilter.MinFilter(3)).crop((1, 1, cells[0] + 1, cells[1] + 1))
    paper = paper.resize(gray.size, Image.Resampling.BILINEAR).point(lambda v: 255 if v > 200 else 0)
    ink = ImageChops.multiply(ink, paper)
    # Nothing right at the border counts: that is where a sliver of the paper's edge shows.
    edge = max(2, min(ink.size) // 100)
    framed = Image.new("L", ink.size)
    framed.paste(ink.crop((edge, edge, ink.width - edge, ink.height - edge)), (edge, edge))
    return framed, paper


def _mean_of_lines(mask: Image.Image, size: tuple[int, int]) -> list[float]:
    """Ink pixels in each row (size 1 x height) or column (width x 1) of a mask."""
    along = mask.width if size[0] == 1 else mask.height
    return [v / 255 * along for v in mask.convert("F").resize(size, Image.Resampling.BOX).get_flattened_data()]


def _level_angle(mask: Image.Image) -> int:
    """The turn that makes the text lines level: that is when the rows differ the most."""
    small = mask.resize((max(1, mask.width // 2), max(1, mask.height // 2)), Image.Resampling.BOX)

    def score(angle: int) -> float:
        turned = small.rotate(angle, resample=Image.Resampling.BILINEAR, expand=True)
        rows = _mean_of_lines(turned, (1, turned.height))
        return sum((b - a) ** 2 for a, b in zip(rows, rows[1:]))

    scores = {angle: score(angle) for angle in range(-20, 21, 2)}
    best = max(scores, key=scores.__getitem__)
    for angle in (best - 1, best + 1):
        scores[angle] = score(angle)
    return max(scores, key=scores.__getitem__)


def _turned(mask: Image.Image, angle: int) -> Image.Image:
    turned = mask.rotate(angle, resample=Image.Resampling.BILINEAR, expand=True)
    return turned.point(lambda v: 255 if v > 100 else 0)


def _text_extent(sums: list[float], least: float) -> tuple[int, int] | None:
    """First and last row or column that holds text, ignoring specks."""
    blocks: list[tuple[int, int, float]] = []
    start = end = 0
    peak, gap, inside = 0.0, 0, False
    for i, value in enumerate([*sums, 0.0, 0.0, 0.0, 0.0]):
        if value >= least:
            if not inside:
                start, peak, inside = i, 0.0, True
            end, gap, peak = i, 0, max(peak, value)
        elif inside:
            gap += 1
            if gap > 3:
                blocks.append((start, end, peak))
                inside = False
    # A block is a line of text (some rows tall) or a drawn line (thin but long).
    kept = [(a, b) for a, b, top in blocks if b - a >= 3 or top >= 10 * least]
    return (kept[0][0], kept[-1][1]) if kept else None


def _runs(line: list[int], longest_break: int = 2) -> Iterator[tuple[int, int]]:
    """Start and end of each stretch of ink along a line, joined over very short breaks."""
    start = last = None
    for i, value in enumerate(line):
        if not value:
            continue
        if start is None:
            start = i
        elif i - last > longest_break + 1:
            yield start, last
            start = i
        last = i
    if start is not None:
        yield start, last


def _looks_finished(page_img: Image.Image) -> bool:
    """True when something shows that the text ends on this page.

    The text stops with paper to spare, or a closing block stands apart low down, or there is a
    line to sign on. A page 1 of 2 has none of these: its text runs on to the bottom.
    """
    ink, paper = _ink_and_paper(page_img)
    angle = _level_angle(ink)
    mask = _turned(ink, angle)
    rows = _mean_of_lines(mask, (1, mask.height))
    speck = max(4, 0.012 * mask.width)
    ys = _text_extent(rows, speck)
    xs = _text_extent(_mean_of_lines(mask, (mask.width, 1)), speck)
    if ys is None or xs is None:
        return False
    (top, bottom), (left, right) = ys, xs
    width, height = right - left + 1, bottom - top + 1
    # Rows where lit paper reaches right across the text column. Empty rows only count if
    # they are such rows: a shadow hides ink and would otherwise look like blank paper.
    across_paper = _turned(paper, angle).crop((left, 0, right + 1, mask.height))
    lit = [v > 0.8 * width for v in _mean_of_lines(across_paper, (1, mask.height))]
    # Short text alone is not enough: under a tall heading, the text of a page 1 is short too.
    if height < FULL_PAGE_TEXT_ASPECT * width and sum(lit[bottom:]) >= 0.25 * width:
        return True

    blank = 0
    for y in range(top, bottom + 1):
        if rows[y] < 0.004 * width:
            blank = blank + 1 if lit[y] else 0
            continue
        # What follows must be more than a page number alone at the foot.
        if blank >= CLOSING_GAP * width and (y - top) / height > 0.5 and bottom - y >= 0.035 * width:
            return True
        blank = 0

    low = top + int(0.65 * height)
    band = mask.crop((left, low, right + 1, min(mask.height, bottom + 2)))
    if band.height < 2:
        return False
    across = band.load()
    # A table has long upright lines too, and its cell borders are not places to sign.
    uprights = [
        x for x in range(band.width)
        if any(b - a >= 0.5 * band.height for a, b in _runs(
            [across[x, y] or across[min(x + 1, band.width - 1), y] for y in range(band.height)]
        ))
    ]
    if uprights and uprights[-1] - uprights[0] >= 0.1 * width:
        return False
    pixels = mask.load()
    for y in range(low, min(mask.height - 1, bottom + 1)):
        line = [pixels[x, y] or pixels[x, y + 1] for x in range(left, right + 1)]
        for a, b in _runs(line):
            if not 0.15 * width <= b - a <= 0.5 * width:
                continue
            # A drawn line is nearly unbroken. A row through letters is mostly gaps.
            if sum(1 for value in line[a : b + 1] if value) < 0.9 * (b - a + 1):
                continue

            def share(dy: int) -> float:
                if not 0 <= y + dy < mask.height:
                    return 0.0
                return sum(1 for x in range(left + a, left + b + 1) if pixels[x, y + dy]) / (b - a + 1)

            # A line with little just above and below it, unlike a row of words.
            if all(share(dy) < 0.3 for dy in (-5, -4, -3, 3, 4, 5, 6)):
                return True
    return False


def _detect_page_missing(
    thumb: Image.Image,
    paper_bbox: tuple[int, int, int, int] | None,
    *,
    pdf_page_text: str | None = None,
) -> tuple[bool, dict[str, object]]:
    """Detect single-page contract uploads that stop after page 1 without page 2 or signatures."""
    if paper_bbox is None:
        return False, {"reason": "page_missing", "detected_pages": 0}

    if pdf_page_text is not None and pdf_page_text.strip():
        has_sig = bool(_SIGNATURE_RE.search(pdf_page_text))
        has_cont = bool(_CONTINUATION_RE.search(pdf_page_text))
        if has_sig and not has_cont:
            return False, {"reason": "page_missing", "pdf_has_signature": True}
        if has_cont:
            return True, {"reason": "page_missing", "pdf_continuation_cue": True}
        return False, {"reason": "page_missing", "pdf_single_page": True}

    region = thumb.crop(paper_bbox)
    if _has_middle_gutter(region):
        return False, {"reason": "page_missing", "detected_pages": 2}

    rw, rh = region.size
    if rw > rh * 1.05:
        if not _is_sideways_text(region):
            return False, {"reason": "page_missing", "detected_pages": 1, "landscape_upright": True}
        # Handle 90deg / 270deg sideways single-page photos without EXIF orientation.
        turns = [region.transpose(rot) for rot in (Image.Transpose.ROTATE_90, Image.Transpose.ROTATE_270)]
        for oriented in turns:
            missing, stats = _single_page_dense_continuation(oriented)
            if missing and not any(_looks_finished(turn) for turn in turns):
                return True, {"reason": "page_missing", "detected_pages": 1, "rotated_90": True, **stats}
        return False, {"reason": "page_missing", "detected_pages": 1, "rotated_90": True}

    missing, stats = _single_page_dense_continuation(region)
    # Dense text to the bottom is not enough to refuse: a full one-page contract has that too.
    missing = missing and not _looks_finished(region)
    return missing, {"reason": "page_missing", "detected_pages": 1, **stats}


# What makes a picture a screenshot, and not a photograph. See _is_screenshot.
SCREENSHOT_FLAT_SHARE = 0.85  # camera noise breaks this, so a photo may fill little of the frame
SCREENSHOT_SOFT_EDGE_SHARE = 0.5  # glare fades into the page; a drawn white box stops at its edge
SCREENSHOT_BOXES = 2  # chat bubbles or cards one above another
# A dense chat saved as JPEG is less flat. It is let through only with all of it: phone shape,
# plain top and bottom rows, and this many boxes that stay on their own side, as bubbles do and
# the stripes of a table do not.
DENSE_CHAT_FLAT_SHARE = 0.75
DENSE_CHAT_BOXES = 3
# A short crop may hold one card only. It is let through only when nearly all of it is exact
# colour and an app's bars run above and below it.
ONE_CARD_FLAT_SHARE = 0.9
BAR_HEIGHT_SHARE = 0.04
BARS_UNLIKE = 30  # a light app's header and message box differ; a desk above and below a page does not
DARK_GROUND = 60  # a dark theme, where the two bars may match
PHONE_SCREEN_ASPECT = 1.95  # taller than a 16:9 camera photo
BRIGHT_WRITING_SHARE = 0.0005  # white writing on a dark theme; a dim photo has next to none


def _flat_share(gray: Image.Image) -> float:
    """Of the pixels neither blown out nor crushed to black, the share equal to the next right and down.

    0 when too little of the picture is left to judge.
    """
    moved = ImageChops.lighter(
        ImageChops.difference(gray, ImageChops.offset(gray, 1, 0)),
        ImageChops.difference(gray, ImageChops.offset(gray, 0, 1)),
    )
    hist = moved.histogram(gray.point(lambda v: 255 if 6 <= v < 250 else 0))
    judged = sum(hist)
    return hist[0] / judged if judged >= 0.2 * gray.width * gray.height else 0.0


def _soft_edge_share(gray: Image.Image) -> float:
    """Of the pixels just outside the blown-out areas, the share nearly as bright as they are."""
    blown = gray.point(lambda v: 255 if v >= 250 else 0)
    ring = ImageChops.subtract(blown.filter(ImageFilter.MaxFilter(7)), blown)
    hist = gray.histogram(ring)
    return sum(hist[244:250]) / max(1, sum(hist))


def _stacked_boxes(gray: Image.Image, *, one_sided: bool = False) -> int:
    """The most boxes of one flat colour, parted by one other colour, in a column near either side.

    With `one_sided`, a box is not counted when its colour fills half of the same height on the far side.
    """
    width, height = gray.size
    best = 0
    for share in (0.035, 0.045, 0.055, 0.945, 0.955, 0.965):
        x = int(width * share)
        column = list(gray.crop((x, 0, x + 1, height)).get_flattened_data())
        far = list(gray.crop((width - 1 - x, 0, width - x, height)).get_flattened_data()) if one_sided else []
        runs, start = [], 0
        for y in range(1, height + 1):
            if y == height or abs(column[y] - column[start]) > 1:
                runs.append((column[start], y - start))
                start = y
        boxes = Counter(value for value, length in runs if length >= 0.06 * width)
        grounds = Counter(value for value, length in runs if length >= 0.012 * width)
        for box, _ in boxes.most_common(3):
            for ground, _ in grounds.most_common(3):
                if abs(box - ground) < 8:
                    continue
                # A box counts only with the ground both above and below it: one stripe
                # across a plain margin does not make two.
                count, above, open_box, y, across = 0, False, False, 0, False
                for value, length in runs:
                    top, y = y, y + length
                    if abs(value - ground) <= 1 and length >= 0.012 * width:
                        count, above, open_box = count + (open_box and not across), True, False
                    elif abs(value - box) <= 1 and length >= 0.06 * width:
                        open_box, above = above, False
                        across = one_sided and sum(abs(other - value) <= 2 for other in far[top:y]) >= 0.5 * length
                best = max(best, count)
    return best


def _one_colour_row(gray: Image.Image, y: int) -> bool:
    row = gray.crop((0, y, gray.width, y + 1)).histogram()
    most = max(range(256), key=row.__getitem__)
    return sum(row[max(0, most - 1) : most + 2]) >= 0.85 * gray.width


def _app_bars(gray: Image.Image) -> bool:
    """A bar of one colour along the top and along the bottom, both unlike the ground between them.

    The two bars must also differ from each other, unless the ground is dark: a page photographed
    on a plain desk has the same colour above and below it.
    """
    width, height = gray.size
    column = list(gray.crop((1, 0, 2, height)).get_flattened_data())
    ground = Counter(column).most_common(1)[0][0]
    for ys in (range(height), range(height - 1, -1, -1)):
        length = next((n for n, y in enumerate(ys) if abs(column[y] - column[ys[0]]) > 1), height)
        if length < BAR_HEIGHT_SHARE * height or abs(column[ys[0]] - ground) < 8:
            return False
        if not _one_colour_row(gray, ys[length - 1]):
            return False
    return ground < DARK_GROUND or abs(column[0] - column[-1]) >= BARS_UNLIKE


def _is_screenshot(image: Image.Image) -> bool:
    """A picture of a phone screen, such as a chat with the offer in it.

    It has no glare, shadow or paper edge to check. It must be flat, exact colour with no bright
    area that fades out as glare does, and have either chat bubbles one above another or the
    shape of a phone screen with a plain top and bottom row. A less flat picture needs the shape,
    the rows and more bubbles; a single card needs flatter colour and an app's bars.
    """
    gray = image.convert("L")
    flat = _flat_share(gray)
    if flat < DENSE_CHAT_FLAT_SHARE or _soft_edge_share(gray) > SCREENSHOT_SOFT_EDGE_SHARE:
        return False
    phone = (gray.height >= PHONE_SCREEN_ASPECT * gray.width
             and _one_colour_row(gray, 0) and _one_colour_row(gray, gray.height - 1))
    if flat < SCREENSHOT_FLAT_SHARE:
        return phone and _stacked_boxes(gray, one_sided=True) >= DENSE_CHAT_BOXES
    if phone:
        return True
    boxes = _stacked_boxes(gray)
    return boxes >= SCREENSHOT_BOXES or (
        flat >= ONE_CARD_FLAT_SHARE and _stacked_boxes(gray, one_sided=True) >= 1 and _app_bars(gray))


def check_page_quality(
    image: Image.Image,
    page_number: int,
    *,
    total_pages: int = 1,
    check_completeness: bool = True,
    pdf_page_text: str | None = None,
) -> list[QualityIssue]:
    """Check one rendered document page for retake reasons using local pixel heuristics only."""
    issues: list[QualityIssue] = []
    width, height = image.size
    long_side = max(width, height)

    if long_side < MIN_LONG_SIDE_PX:
        issues.append(
            QualityIssue(
                code="low_resolution",
                page=page_number,
                message=(
                    f"Page {page_number} is too small ({width}x{height}px). "
                    f"Please retake the photo closer, because it needs at least {MIN_LONG_SIDE_PX}px on the long side."
                ),
                details={
                    "reason": "too_small",
                    "width": width,
                    "height": height,
                    "min_long_side": MIN_LONG_SIDE_PX,
                },
            )
        )
        return issues

    thumb = _prepare_analysis_gray(image)
    full_hist = thumb.histogram()
    paper_bbox = _find_paper_bbox(thumb)

    screen: list[bool] = []

    def screenshot() -> bool:
        # Asked only when a check is about to refuse, so a good page costs nothing more.
        if not screen:
            screen.append(_is_screenshot(image))
        return screen[0]

    is_dark, dark_stats = _detect_too_dark(thumb, full_hist, paper_bbox)
    # A dark-theme screen has bright writing. A picture with none is still too dark to read.
    bright_writing = sum(full_hist[175:]) >= BRIGHT_WRITING_SHARE * sum(full_hist)
    if is_dark and not (bright_writing and screenshot()):
        issues.append(
            QualityIssue(
                code="unreadable_file",
                page=page_number,
                message=(
                    f"Page {page_number} is too dark. "
                    "Please retake the photo in brighter lighting, because dark shadows hide text."
                ),
                details=dark_stats,
            )
        )

    has_glare, glare_stats = _detect_glare(thumb, paper_bbox)
    if has_glare and not screenshot():
        issues.append(
            QualityIssue(
                code="glare_detected",
                page=page_number,
                message=(
                    f"Glare detected on page {page_number}. "
                    "Please retake the photo without flash or reflections, because glare covers numbers or text."
                ),
                details=glare_stats,
            )
        )

    is_blurry, blur_stats = _detect_blurry(thumb, paper_bbox)
    if is_blurry:
        issues.append(
            QualityIssue(
                code="unreadable_file",
                page=page_number,
                message=(
                    f"Page {page_number} is blurry. "
                    "Please retake a steady, in-focus photo, because text edges are not sharp enough to verify."
                ),
                details=blur_stats,
            )
        )

    # A screen has no paper edge for the writing to run off.
    is_cut_off, cut_stats = _detect_cut_off(thumb, paper_bbox)
    is_cut_off = is_cut_off and not screenshot()
    if is_cut_off:
        issues.append(
            QualityIssue(
                code="unreadable_file",
                page=page_number,
                message=(
                    f"Page {page_number} is cut off at the edge. "
                    "Please retake the photo with all four margins inside the frame, because key lines are cropped."
                ),
                details=cut_stats,
            )
        )

    if check_completeness and total_pages == 1 and not is_cut_off:
        missing_page, missing_stats = _detect_page_missing(
            thumb, paper_bbox, pdf_page_text=pdf_page_text
        )
        if missing_page and not screenshot():
            issues.append(
                QualityIssue(
                    code="unreadable_file",
                    page=page_number,
                    message=(
                        "Page 2 appears to be missing from this contract photo. "
                        "Please retake the photo showing all pages of the contract, because missing pages hide terms. "
                        "If this one page is the whole contract, check that the signatures at its end are in the photo "
                        "and that the photo is not upside down."
                    ),
                    details=missing_stats,
                )
            )

    return issues


def model_image_setting() -> str:
    """The model image setting in force, refused if it is not one of the forms above."""
    value = os.environ.get(MODEL_IMAGE_ENV, "").strip().lower() or "png"
    if not re.fullmatch(r"(?:png|jpeg:[1-9]\d(?::[1-9]\d{2,4})?)(?:\+ultra_high)?", value):
        raise ValueError(
            f'{MODEL_IMAGE_ENV} must be "png", "jpeg:<quality>" or "jpeg:<quality>:<longest side>", '
            'each optionally followed by "+ultra_high"'
        )
    return value


def _prepare_model_image(image: Image.Image, encoding: str = "png") -> tuple[bytes, int, int]:
    """Encode image for the model, optionally upscaling moderately if borderline (no sharpening/contrast)."""
    rgb = image.convert("RGB")
    width, height = rgb.size
    long_side = max(width, height)
    kind, *rest = encoding.split(":")
    side = int(rest[1]) if len(rest) > 1 else None
    if kind == "jpeg":
        side = min(side or MAX_SIDE_PIXELS, MAX_SIDE_PIXELS)

    # Per issue #9 test findings: enlarging helped 3/15 borderline images; skip sharpening/contrast.
    scale = 1.5 if side is None else min(1.5, side / long_side)  # never enlarge only to shrink again
    if MIN_LONG_SIDE_PX <= long_side < UPSCALE_THRESHOLD_PX and scale > 1:
        rgb = rgb.resize(
            (int(round(width * scale)), int(round(height * scale))),
            Image.Resampling.LANCZOS,
        )

    buf = io.BytesIO()
    if side is not None and max(rgb.size) > side:
        rgb.thumbnail((side, side), Image.Resampling.LANCZOS)
    if kind == "png":
        rgb.save(buf, format="PNG")
    else:
        rgb.save(buf, format="JPEG", quality=int(rest[0]))
    return buf.getvalue(), rgb.width, rgb.height


def page_shrink(page_width: float, page_height: float, total_pages: int, dpi: int = DEFAULT_PDF_DPI) -> float:
    """How much smaller than dpi a page of this size in points is drawn: 1 for an ordinary page.

    Some phone apps make a PDF page as large as the photo, which at full dpi is far over 20
    megapixels. ValueError for a shape that cannot be drawn within the caps and still be read.
    """
    width, height = page_width * dpi / 72, page_height * dpi / 72
    if not (0 < width < 1e7 and 0 < height < 1e7):  # also refuses infinity and "not a number"
        raise ValueError("page size")
    budget = min(MAX_PAGE_PIXELS, MAX_PDF_PIXELS // total_pages)
    shrink = min(1.0, math.sqrt(budget / (math.ceil(width) * math.ceil(height))))
    # Each side is rounded up when drawn, which on a very narrow page adds a lot.
    while math.ceil(width * shrink) * math.ceil(height * shrink) > budget:
        shrink *= 0.999
    if max(width, height) * shrink > MAX_SIDE_PIXELS or (
        shrink < 1 and min(width, height) * shrink < MIN_SHRUNK_SIDE_PIXELS
    ):
        raise ValueError("page shape")
    return shrink


def draw_page(page: pymupdf.Page, total_pages: int, dpi: int = DEFAULT_PDF_DPI) -> pymupdf.Pixmap:
    """Draw one page at dpi, or smaller when it is so large that it would pass its share of the caps."""
    shrink = page_shrink(page.rect.width, page.rect.height, total_pages, dpi)
    if shrink == 1:
        return page.get_pixmap(dpi=dpi, alpha=False)
    scale = dpi / 72 * shrink
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)


# A page's own text is used only when nothing else on it could say something: pictures that
# together cover more than a tenth of it, one a quarter as wide or one outside the top and
# bottom margins (where a logo sits), curves as writing or outlined letters leave, a note,
# stamp or form field.
MAX_PICTURE_SHARE = 0.1
MAX_PICTURE_WIDTH = 0.25
MAX_CURVES = 20
PICTURE_MARGIN = 0.15
MAX_CONTENT_BYTES = 200_000


def _layer_text(page) -> str | None:
    """A PDF page's own text, or None when the page may say more than its text does."""
    if page.first_annot is not None or page.first_widget is not None or len(page.read_contents()) > MAX_CONTENT_BYTES:
        return None
    boxes = [pymupdf.Rect(picture["bbox"]) for picture in page.get_image_info()]
    widest = MAX_PICTURE_WIDTH * min(page.rect.width, page.rect.height)
    if sum(box.get_area() for box in boxes) > MAX_PICTURE_SHARE * page.rect.get_area() or any(
        max(box.width, box.height) > widest
        or PICTURE_MARGIN * page.rect.height < box.y1 and box.y0 < (1 - PICTURE_MARGIN) * page.rect.height
        for box in boxes
    ):
        return None
    if sum(item[0] == "c" for drawing in page.get_cdrawings() for item in drawing["items"]) > MAX_CURVES:
        return None
    return page.get_text("text").strip() or None


def load_document_pages(
    path: str | Path,
    pdf_dpi: int = DEFAULT_PDF_DPI,
    *,
    check_completeness: bool = True,
) -> tuple[list[PageImage], QualityReport]:
    """Load an image or multi-page PDF into PageImage objects and run retake quality checks."""
    doc_path = Path(path)
    if not doc_path.exists():
        raise FileNotFoundError(f"Document not found: {doc_path}")

    suffix = doc_path.suffix.lower()
    pages: list[PageImage] = []
    issues: list[QualityIssue] = []
    encoding, _, detail = model_image_setting().partition("+")

    if suffix == ".pdf":
        with pymupdf.open(doc_path) as pdf:
            total_pages = len(pdf)
            if encoding == "png" and total_pages > MAX_PNG_PAGES:
                encoding = LONG_DOCUMENT_IMAGE
            mime_type = "image/png" if encoding == "png" else "image/jpeg"
            for idx, page in enumerate(pdf, start=1):
                pix = draw_page(page, total_pages, pdf_dpi)
                pil_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                pdf_text = (page.get_text("text").strip() or None) if total_pages == 1 else None
                issues.extend(
                    check_page_quality(
                        pil_img,
                        idx,
                        total_pages=total_pages,
                        check_completeness=check_completeness,
                        pdf_page_text=pdf_text,
                    )
                )
                png_bytes, out_w, out_h = _prepare_model_image(pil_img, encoding)
                pages.append(
                    PageImage(
                        page_number=idx,
                        png_bytes=png_bytes,
                        layer_text=_layer_text(page),
                        mime_type=mime_type,
                        ultra_high=detail == "ultra_high",
                        width=out_w,
                        height=out_h,
                        original_width=pil_img.width,
                        original_height=pil_img.height,
                    )
                )
    elif suffix in SUPPORTED_IMAGE_EXTS:
        with Image.open(doc_path) as raw_img:
            pil_img = ImageOps.exif_transpose(raw_img)
            issues.extend(
                check_page_quality(
                    pil_img,
                    1,
                    total_pages=1,
                    check_completeness=check_completeness,
                )
            )
            png_bytes, out_w, out_h = _prepare_model_image(pil_img, encoding)
            pages.append(
                PageImage(
                    page_number=1,
                    png_bytes=png_bytes,
                    mime_type="image/png" if encoding == "png" else "image/jpeg",
                    ultra_high=detail == "ultra_high",
                    width=out_w,
                    height=out_h,
                    original_width=pil_img.width,
                    original_height=pil_img.height,
                )
            )
    else:
        raise ValueError(
            f"Unsupported document format {suffix!r}. Expected PDF or image ({sorted(SUPPORTED_IMAGE_EXTS)})."
        )

    report = QualityReport(
        needs_retake=len(issues) > 0,
        issues=issues,
        page_count=len(pages),
    )
    return pages, report


def build_quality_report_from_images(
    images: Iterable[Image.Image],
    *,
    check_completeness: bool = True,
) -> QualityReport:
    """Helper for testing quality checks directly on in-memory PIL images."""
    img_list = list(images)
    issues: list[QualityIssue] = []
    for idx, img in enumerate(img_list, start=1):
        issues.extend(
            check_page_quality(
                img,
                idx,
                total_pages=len(img_list),
                check_completeness=check_completeness,
            )
        )
    return QualityReport(needs_retake=len(issues) > 0, issues=issues, page_count=len(img_list))
