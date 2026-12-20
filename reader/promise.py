"""Promise reader for WhatsApp pasted text, chat screenshots, and job posters."""

from __future__ import annotations

from pathlib import Path
import re

from reader.adapters import AnthropicVisionAdapter, GeminiVisionAdapter, ModelAdapter
from reader.preprocess import DEFAULT_PDF_DPI, PageImage, load_document_pages
from reader.schema import ALL_FACT_NAMES, FACT_NAMES, DocumentReading, Fact, QualityReport
from reader.verifier import verify_dual_readings

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_HINGLISH_HINT_RE = re.compile(
    r"\b(?:hazaar|hazar|lagbhag|lagega|dena|khana|rehna|pagar|chutti|ghante|mahina|saal|dedh|dhai|assi|pachas)\b",
    re.IGNORECASE,
)
_WA_PREFIX_RE = re.compile(
    r"^\s*\[\d{1,2}/\d{1,2}/\d{2,4},\s*\d{1,2}:\d{2}(?:\s*[AP]M)?\]\s*[^:\n]+:\s*",
    re.IGNORECASE,
)
_WA_FORWARDED_RE = re.compile(r"^\s*Forwarded(?:\s+many\s+times)?\s*$", re.IGNORECASE)


def clean_chat_noise(text: str) -> str:
    """Strip WhatsApp export metadata (timestamps, Forwarded labels) while keeping message lines."""
    cleaned = text.replace("\u200e", "").replace("\u200f", "").replace("\ufeff", "")
    lines: list[str] = []
    for raw_line in cleaned.splitlines():
        line = _WA_PREFIX_RE.sub("", raw_line).strip()
        if not line or _WA_FORWARDED_RE.match(line):
            continue
        lines.append(line)
    return "\n".join(lines)


def detect_promise_language(text: str) -> str:
    """Return canonical DocumentLanguage ('en' | 'hi' | 'ar') for a promise text."""
    if _DEVANAGARI_RE.search(text) or _HINGLISH_HINT_RE.search(text):
        return "hi"
    if _ARABIC_RE.search(text):
        return "ar"
    return "en"


def read_promise(
    text: str | None = None,
    path: str | Path | None = None,
    *,
    adapter_a: ModelAdapter | None = None,
    adapter_b: ModelAdapter | None = None,
    language_hint: str | None = None,
    pdf_dpi: int = DEFAULT_PDF_DPI,
    skip_models_on_retake: bool = True,
    include_recruiter_facts: bool = False,
) -> DocumentReading:
    """Read a WhatsApp text, chat screenshot, or job poster into the canonical DocumentReading shape.

    Exactly one of `text` or `path` must be supplied.
    """
    has_text = text is not None
    has_path = path is not None
    if has_text == has_path:
        raise ValueError("Exactly one of 'text' or 'path' must be provided to read_promise().")

    if adapter_a is None:
        adapter_a = GeminiVisionAdapter()
    if adapter_b is None:
        adapter_b = AnthropicVisionAdapter()
    if adapter_a.family == adapter_b.family:
        raise ValueError(
            f"Dual promise readings must use different model families, got {adapter_a.family!r} for both slots."
        )

    if has_text:
        assert text is not None
        if not text.strip():
            raise ValueError("Promise text cannot be empty.")
        cleaned_text = clean_chat_noise(text)
        lang = language_hint or detect_promise_language(cleaned_text)
        pages = [PageImage(page_number=1, png_bytes=b"", width=0, height=0, text=cleaned_text)]
        quality = QualityReport(needs_retake=False, issues=[], page_count=1)
        source_corpus: str | None = cleaned_text
    else:
        assert path is not None
        pages, quality = load_document_pages(path, pdf_dpi=pdf_dpi, check_completeness=False)
        lang = language_hint or "en"
        source_corpus = None

    fact_list = ALL_FACT_NAMES if include_recruiter_facts else FACT_NAMES
    notes = [issue.message for issue in quality.issues]
    if quality.needs_retake and skip_models_on_retake:
        facts = [
            Fact(
                fact=name,
                status="cannot_verify",
                value=None,
                unit=None,
                source_text=None,
                page=None,
                reading_a=None,
                reading_b=None,
            )
            for name in fact_list
        ]
        return DocumentReading(
            language_hint=lang,
            page_count=len(pages),
            model_a=f"{adapter_a.family}:{adapter_a.model_id}",
            model_b=f"{adapter_b.family}:{adapter_b.model_id}",
            quality=quality,
            facts=facts,
            notes=notes,
        )

    reading_a_map = adapter_a.read_document(
        pages=pages,
        mode="direct_original",
        language_hint=lang,
        document_kind="promise",
    )
    reading_b_map = adapter_b.read_document(
        pages=pages,
        mode="via_english",
        language_hint=lang,
        document_kind="promise",
    )
    facts = verify_dual_readings(
        reading_a_map,
        reading_b_map,
        promise_mode=True,
        source_text_corpus=source_corpus,
        include_recruiter_facts=include_recruiter_facts,
    )

    return DocumentReading(
        language_hint=lang,
        page_count=len(pages),
        model_a=f"{adapter_a.family}:{adapter_a.model_id}",
        model_b=f"{adapter_b.family}:{adapter_b.model_id}",
        quality=quality,
        facts=facts,
        notes=notes,
    )
