"""Page images built in memory from an upload; nothing is written to disk.

There are no text positions, so a "line" is found by looking at the whole page
again in two larger, overlapping horizontal sections sent together. They keep
the full width, so columns are never cut, and overlap by 24% of the page height,
so any block of text shorter than that is whole in at least one of them.
"""

from __future__ import annotations

import io

from PIL import Image, ImageOps
import pymupdf

READ_PDF_DPI = 200
ZOOM_PDF_DPI = 300
BANDS = ((0.0, 0.62), (0.38, 1.0))
MAX_BAND_SIDE = 2200
MAX_FULL_SIDE = 2400
# A PDF page is never rendered larger than this: enough for any section sent.
MAX_RENDER_SIDE = 3600
MAX_ZOOM = 2.0


def render_pages(contents: bytes, extension: str, *, dpi: int = READ_PDF_DPI) -> list[Image.Image]:
    if extension == ".pdf":
        with pymupdf.open(stream=contents, filetype="pdf") as document:
            pages = []
            for page in document:
                longest = max(page.rect.width, page.rect.height)
                pix = page.get_pixmap(dpi=max(1, min(dpi, int(MAX_RENDER_SIDE * 72 / longest))), alpha=False)
                pages.append(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
            return pages
    with Image.open(io.BytesIO(contents)) as raw:
        return [ImageOps.exif_transpose(raw).convert("RGB")]


def png(image: Image.Image) -> bytes:
    with io.BytesIO() as stream:
        image.save(stream, format="PNG")
        return stream.getvalue()


def full_page(image: Image.Image) -> bytes:
    """The whole page, shrunk if a very large photo would be too big to send."""
    scale = MAX_FULL_SIDE / max(image.size)
    if scale < 1:
        size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        image = image.resize(size, Image.Resampling.LANCZOS)
    return png(image)


def bands(image: Image.Image) -> list[bytes]:
    """The page as two larger overlapping sections, top first."""
    out = []
    for top, bottom in BANDS:
        part = image.crop((0, int(image.height * top), image.width, int(round(image.height * bottom))))
        scale = min(MAX_ZOOM, MAX_BAND_SIDE / max(part.size))
        if scale != 1:
            size = (max(1, round(part.width * scale)), max(1, round(part.height * scale)))
            part = part.resize(size, Image.Resampling.LANCZOS)
        out.append(png(part))
    return out
