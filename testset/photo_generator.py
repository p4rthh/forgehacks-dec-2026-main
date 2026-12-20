"""Generate 46 invented phone-like photos from the two official demo forms in testset/photos/."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFilter
import pymupdf

PUBLIC_CONTRACTS_DIR = Path(__file__).resolve().parent / "public_contracts"
PHOTOS_DIR = Path(__file__).resolve().parent / "photos"

_SCENARIO_PLAN: tuple[tuple[str, str, str | None, str], ...] = (
    # Good ("ok") photos: 14 across Saudi Estigdam & UAE FAHR
    ("saudi_estigdam", "clean", None, "ok"),
    ("uae_fahr", "clean", None, "ok"),
    ("saudi_estigdam", "clean", None, "ok"),
    ("uae_fahr", "clean", None, "ok"),
    ("saudi_estigdam", "clean", None, "ok"),
    ("uae_fahr", "clean", None, "ok"),
    ("saudi_estigdam", "slightly_tilted", None, "ok"),
    ("uae_fahr", "slightly_tilted", None, "ok"),
    ("saudi_estigdam", "slightly_tilted", None, "ok"),
    ("uae_fahr", "slightly_tilted", None, "ok"),
    ("saudi_estigdam", "strongly_tilted", None, "ok"),
    ("uae_fahr", "strongly_tilted", None, "ok"),
    ("saudi_estigdam", "screenshot_of_photo", None, "ok"),
    ("uae_fahr", "screenshot_of_photo", None, "ok"),
    # Blurry: 5
    ("saudi_estigdam", "blurred", "blurry", "needs_retake"),
    ("uae_fahr", "blurred", "blurry", "needs_retake"),
    ("saudi_estigdam", "blurred", "blurry", "needs_retake"),
    ("uae_fahr", "blurred", "blurry", "needs_retake"),
    ("saudi_estigdam", "blurred", "blurry", "needs_retake"),
    # Too dark (low light): 4
    ("saudi_estigdam", "low_light", "too_dark", "needs_retake"),
    ("uae_fahr", "low_light", "too_dark", "needs_retake"),
    ("saudi_estigdam", "low_light", "too_dark", "needs_retake"),
    ("uae_fahr", "low_light", "too_dark", "needs_retake"),
    # Glare over a key line: 5
    ("saudi_estigdam", "glare", "glare", "needs_retake"),
    ("uae_fahr", "glare", "glare", "needs_retake"),
    ("saudi_estigdam", "glare", "glare", "needs_retake"),
    ("uae_fahr", "glare", "glare", "needs_retake"),
    ("saudi_estigdam", "glare", "glare", "needs_retake"),
    # Edge cut off (pay or hours line partly missing): 5
    ("saudi_estigdam", "cut_off", "cut_off", "needs_retake"),
    ("uae_fahr", "cut_off", "cut_off", "needs_retake"),
    ("saudi_estigdam", "cut_off", "cut_off", "needs_retake"),
    ("uae_fahr", "cut_off", "cut_off", "needs_retake"),
    ("saudi_estigdam", "cut_off", "cut_off", "needs_retake"),
    # Page 2 missing: 4
    ("saudi_estigdam", "page_2_missing", "page_missing", "needs_retake"),
    ("uae_fahr", "page_2_missing", "page_missing", "needs_retake"),
    ("saudi_estigdam", "page_2_missing", "page_missing", "needs_retake"),
    ("uae_fahr", "page_2_missing", "page_missing", "needs_retake"),
    # Too small (<900px long side): 3
    ("saudi_estigdam", "too_small", "too_small", "needs_retake"),
    ("uae_fahr", "too_small", "too_small", "needs_retake"),
    ("saudi_estigdam", "too_small", "too_small", "needs_retake"),
    # Regression cases (vertical spread, dark-mode UI, rotated 90deg missing, viewer blur, framed cut-off, ambient glare): 6
    ("saudi_estigdam", "vertical_spread_ok", None, "ok"),
    ("uae_fahr", "dark_mode_screenshot_ok", None, "ok"),
    ("saudi_estigdam", "rotated_page_missing", "page_missing", "needs_retake"),
    ("uae_fahr", "viewer_blurred", "blurry", "needs_retake"),
    ("saudi_estigdam", "desk_framed_cut_off", "cut_off", "needs_retake"),
    ("uae_fahr", "bright_paper_glare", "glare", "needs_retake"),
)


@dataclass(frozen=True)
class FilledPages:
    page_1: Image.Image
    page_2: Image.Image


def _render_filled_demo_pages(template_source: str, index: int) -> FilledPages:
    """Stamp invented worker pay/hours details onto the official demo form PDFs and rasterize 2 pages."""
    if template_source == "saudi_estigdam":
        pdf_path = PUBLIC_CONTRACTS_DIR / "saudi_estigdam_unified.pdf"
        p1_idx, p2_idx = 1, 2
        currency_ar = "ريال سعودي"
    else:
        pdf_path = PUBLIC_CONTRACTS_DIR / "uae_fahr_non_citizen.pdf"
        p1_idx, p2_idx = 0, 2
        currency_ar = "درهم إماراتي"

    pay = 1500 + (index % 4) * 150
    stamp_html = (
        f"<div dir='rtl' style='background:#fffef6;border:1.5px solid #222;padding:6px 10px;"
        f"font-family:sans-serif;font-size:10pt;color:#111'>"
        f"<b>بيانات تجريبية مختلقة (#{index:03d}):</b> فني تكييف — "
        f"الراتب الأساسي: {pay} {currency_ar} شهرياً — ساعات العمل: 8 ساعات يومياً — يوم واحد راحة أسبوعياً"
        f"</div>"
    )
    sig_html = (
        f"<div dir='rtl' style='background:#fffef6;border:1.5px solid #222;padding:8px 10px;"
        f"font-family:sans-serif;font-size:10pt;color:#111'>"
        f"<b>توقيع الطرف الأول والطرف الثاني (نموذج مختلق #{index:03d})</b> — صفحة 2 من 2"
        f"</div>"
    )

    with pymupdf.open(pdf_path) as doc:
        p1 = doc[p1_idx]
        p1.insert_htmlbox((48, 42, p1.rect.width - 48, 118), stamp_html)
        pix1 = p1.get_pixmap(dpi=135, alpha=False)
        img1 = Image.frombytes("RGB", [pix1.width, pix1.height], pix1.samples)

        p2 = doc[p2_idx]
        p2.insert_htmlbox((48, p2.rect.height - 135, p2.rect.width - 48, p2.rect.height - 45), sig_html)
        pix2 = p2.get_pixmap(dpi=135, alpha=False)
        img2 = Image.frombytes("RGB", [pix2.width, pix2.height], pix2.samples)

    return FilledPages(page_1=img1, page_2=img2)


def _compose_two_page_spread(pages: FilledPages, desk_color: tuple[int, int, int] = (198, 192, 184)) -> Image.Image:
    """Place page 1 and page 2 side by side on a desk surface, modeling a complete contract photo."""
    w1, h1 = pages.page_1.size
    w2, h2 = pages.page_2.size
    pad = 44
    gap = 28
    canvas_w = pad * 2 + w1 + gap + w2
    canvas_h = pad * 2 + max(h1, h2)
    canvas = Image.new("RGB", (canvas_w, canvas_h), desk_color)
    canvas.paste(pages.page_1, (pad, pad))
    canvas.paste(pages.page_2, (pad + w1 + gap, pad))
    return canvas


def _shade_phone_ambient(img: Image.Image, factors: tuple[float, float, float]) -> Image.Image:
    r, g, b = img.split()
    return Image.merge(
        "RGB",
        (
            r.point(lambda v: int(v * factors[0])),
            g.point(lambda v: int(v * factors[1])),
            b.point(lambda v: int(v * factors[2])),
        ),
    )


def _make_phone_variant(
    pages: FilledPages,
    scenario: str,
    index: int,
    rng: random.Random,
) -> Image.Image:
    desk = (196, 190, 182)
    spread = _compose_two_page_spread(pages, desk_color=desk)

    if scenario == "clean":
        return _shade_phone_ambient(spread, (0.94, 0.92, 0.89))

    if scenario == "slightly_tilted":
        angle = rng.choice([-1, 1]) * rng.uniform(2.2, 4.0)
        shaded = _shade_phone_ambient(spread, (0.90, 0.88, 0.84))
        return shaded.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=desk)

    if scenario == "strongly_tilted":
        angle = rng.choice([-1, 1]) * rng.uniform(10.5, 13.5)
        shaded = _shade_phone_ambient(spread, (0.89, 0.87, 0.83))
        return shaded.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=desk)

    if scenario == "screenshot_of_photo":
        tilted = _shade_phone_ambient(spread, (0.90, 0.88, 0.85)).rotate(
            rng.uniform(-2.0, 2.0), resample=Image.Resampling.BICUBIC, expand=True, fillcolor=desk
        )
        screen_w, screen_h = 1080, 1620
        screen = Image.new("RGB", (screen_w, screen_h), (22, 24, 29))
        draw = ImageDraw.Draw(screen)
        draw.rectangle((0, 0, screen_w, 96), fill=(15, 17, 22))
        draw.text((36, 36), f"9:41 AM   Photos — INVENTED #{index:03d}", fill=(220, 224, 230))
        draw.rectangle((0, screen_h - 160, screen_w, screen_h), fill=(15, 17, 22))
        draw.text((64, screen_h - 95), "Share        Crop        Delete", fill=(195, 200, 208))

        target_w = screen_w - 40
        target_h = int(round(tilted.height * (target_w / tilted.width)))
        fitted = tilted.resize((target_w, target_h), Image.Resampling.LANCZOS)
        y_off = (screen_h - target_h) // 2
        screen.paste(fitted, (20, y_off))
        return screen

    if scenario == "blurred":
        radius = rng.uniform(2.7, 3.4)
        return _shade_phone_ambient(spread, (0.90, 0.88, 0.85)).filter(ImageFilter.GaussianBlur(radius=radius))

    if scenario == "low_light":
        scale = rng.uniform(0.28, 0.34)
        return _shade_phone_ambient(spread, (scale, scale * 0.96, scale * 0.90))

    if scenario == "glare":
        shaded = _shade_phone_ambient(spread, (0.85, 0.83, 0.78))
        draw = ImageDraw.Draw(shaded)
        w, h = shaded.size
        # Flash hotspot directly across the upper-left page key pay/hours area.
        cx = int(w * rng.uniform(0.20, 0.32))
        cy = int(h * rng.uniform(0.18, 0.36))
        rx, ry = int(w * 0.14), int(h * 0.14)
        draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(255, 255, 255))
        return shaded

    if scenario == "cut_off":
        # Crop directly into the filled Page 1 clauses (with aspect > 1.08 or clean outer page edge slicing pay/hours text).
        p1 = _shade_phone_ambient(pages.page_1, (0.92, 0.90, 0.86))
        pw, ph = p1.size
        mode = index % 4
        if mode == 0:
            # Top & right edge sliced through stamped pay/hours box (landscape aspect).
            cropped = p1.crop((0, 72, pw - 95, int(ph * 0.62)))
        elif mode == 1:
            # Left & top sliced through Arabic clause block (landscape aspect).
            cropped = p1.crop((110, 68, pw, int(ph * 0.60)))
        elif mode == 2:
            # Left & right cropped tightly through dense Arabic body text (landscape aspect).
            cropped = p1.crop((120, int(ph * 0.15), pw - 120, int(ph * 0.65)))
        else:
            # Bottom & right cropped through mid-body text (landscape aspect).
            cropped = p1.crop((0, int(ph * 0.18), pw - 105, int(ph * 0.68)))
        if max(cropped.size) < 1000:
            scale = 1100 / max(cropped.size)
            cropped = cropped.resize(
                (int(cropped.width * scale), int(cropped.height * scale)),
                Image.Resampling.LANCZOS,
            )
        return cropped

    if scenario == "page_2_missing":
        # Single portrait photo of Page 1 only — Page 2 & signatures completely omitted.
        p1 = _shade_phone_ambient(pages.page_1, (0.92, 0.90, 0.86))
        angle = rng.choice([-1, 1]) * rng.uniform(1.0, 2.5)
        return p1.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=desk)

    if scenario == "too_small":
        sizes = ((640, 450), (720, 505), (800, 560))
        target = sizes[index % len(sizes)]
        return spread.resize(target, Image.Resampling.BILINEAR)

    if scenario == "vertical_spread_ok":
        margin, gap = 56, 54
        w = max(pages.page_1.width, pages.page_2.width) + margin * 2
        h = pages.page_1.height + pages.page_2.height + margin * 2 + gap
        canvas = Image.new("RGB", (w, h), (58, 52, 46))
        canvas.paste(pages.page_1, ((w - pages.page_1.width) // 2, margin))
        canvas.paste(pages.page_2, ((w - pages.page_2.width) // 2, margin + pages.page_1.height + gap))
        return _shade_phone_ambient(canvas, (0.93, 0.91, 0.88))

    if scenario == "dark_mode_screenshot_ok":
        wa = Image.new("RGB", (1080, 1920), (17, 27, 33))
        draw = ImageDraw.Draw(wa)
        draw.rectangle((0, 0, 1080, 120), fill=(32, 44, 51))
        draw.text((40, 44), f"INVENTED Offer Chat #{index:03d} — Dark Mode", fill=(233, 237, 239))
        draw.rounded_rectangle((70, 200, 970, 1520), radius=24, fill=(32, 44, 51))
        for y in range(280, 1440, 36):
            draw.line([(120, y), (910, y)], fill=(245, 245, 245), width=3)
        return wa

    if scenario == "rotated_page_missing":
        p1 = _shade_phone_ambient(pages.page_1, (0.92, 0.90, 0.86))
        return p1.rotate(90, expand=True)

    if scenario == "viewer_blurred":
        screen_w, screen_h = 1200, 1760
        screen = Image.new("RGB", (screen_w, screen_h), (18, 20, 24))
        draw = ImageDraw.Draw(screen)
        draw.rectangle((0, 0, screen_w, 90), fill=(28, 30, 36))
        draw.line([(40, 45), (140, 45)], fill=(240, 240, 240), width=4)
        blurred_spread = _shade_phone_ambient(spread, (0.92, 0.90, 0.86)).filter(ImageFilter.GaussianBlur(radius=4.5))
        target_w = screen_w - 80
        target_h = int(round(blurred_spread.height * (target_w / blurred_spread.width)))
        fitted = blurred_spread.resize((target_w, target_h), Image.Resampling.LANCZOS)
        screen.paste(fitted, (40, (screen_h - target_h) // 2))
        return screen

    if scenario == "desk_framed_cut_off":
        p1 = _shade_phone_ambient(pages.page_1, (0.92, 0.90, 0.86))
        pw, ph = p1.size
        cropped = p1.crop((120, int(ph * 0.15), pw - 120, int(ph * 0.65)))
        if max(cropped.size) < 1000:
            scale = 1100 / max(cropped.size)
            cropped = cropped.resize(
                (int(cropped.width * scale), int(cropped.height * scale)),
                Image.Resampling.LANCZOS,
            )
        border = 28
        framed = Image.new("RGB", (cropped.width + border * 2, cropped.height + border * 2), (24, 24, 28))
        framed.paste(cropped, (border, border))
        return framed

    if scenario == "bright_paper_glare":
        bright = _compose_two_page_spread(pages, desk_color=(236, 235, 232))
        shaded = _shade_phone_ambient(bright, (0.92, 0.92, 0.90))
        draw = ImageDraw.Draw(shaded)
        w, h = shaded.size
        draw.ellipse((int(w * 0.18), int(h * 0.18), int(w * 0.44), int(h * 0.46)), fill=(255, 255, 255))
        return shaded

    raise ValueError(f"Unknown photo scenario: {scenario!r}")


def generate_photos(out_dir: Path = PHOTOS_DIR) -> list[Path]:
    """Generate 46 invented phone-like demo contract photos into `out_dir`."""
    rng = random.Random(20261221)
    out_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []

    for idx, (template, scenario, expected_reason, expected_outcome) in enumerate(_SCENARIO_PLAN, start=1):
        photo_id = f"photo_{idx:03d}"
        photo_dir = out_dir / photo_id
        photo_dir.mkdir(parents=True, exist_ok=True)

        pages = _render_filled_demo_pages(template, idx)
        img = _make_phone_variant(pages, scenario, idx, rng)
        photo_path = photo_dir / "photo.png"
        img.save(photo_path)

        metadata = {
            "photo_id": photo_id,
            "invented": True,
            "template_source": template,
            "scenario": scenario,
            "expected_outcome": expected_outcome,
            "expected_reason": expected_reason,
            "photo_file": "photo.png",
            "width": img.width,
            "height": img.height,
        }
        (photo_dir / "metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        created.append(photo_dir)

    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate ~40 invented phone-like demo contract photos.")
    parser.add_argument("--out-dir", type=Path, default=PHOTOS_DIR, help="Output directory for photo testset.")
    args = parser.parse_args(argv)
    dirs = generate_photos(out_dir=args.out_dir)
    print(f"Generated {len(dirs)} invented photo cases in {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
