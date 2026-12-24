"""Main dual-reading document pipeline."""

from __future__ import annotations

from pathlib import Path

from reader.adapters import ModelAdapter
from reader.preprocess import DEFAULT_PDF_DPI, load_document_pages
from reader.schema import ALL_FACT_NAMES, FACT_NAMES, DocumentReading, Fact
from reader.verifier import verify_dual_readings


class DocumentReaderPipeline:
    """Runs quality checks, two independent readings from distinct model families, and verification."""

    def __init__(
        self,
        adapter_a: ModelAdapter,
        adapter_b: ModelAdapter,
        *,
        require_different_families: bool = True,
        pdf_dpi: int = DEFAULT_PDF_DPI,
        skip_models_on_retake: bool = True,
        include_recruiter_facts: bool = False,
    ) -> None:
        if require_different_families and adapter_a.family == adapter_b.family:
            raise ValueError(
                f"Dual readings must use different model families, got {adapter_a.family!r} for both slots."
            )
        self.adapter_a = adapter_a
        self.adapter_b = adapter_b
        self.pdf_dpi = pdf_dpi
        self.skip_models_on_retake = skip_models_on_retake
        self.include_recruiter_facts = include_recruiter_facts

    def read(
        self,
        path: str | Path,
        language_hint: str = "ar",
        *,
        include_recruiter_facts: bool | None = None,
    ) -> DocumentReading:
        use_recruiter = self.include_recruiter_facts if include_recruiter_facts is None else include_recruiter_facts
        fact_list = ALL_FACT_NAMES if use_recruiter else FACT_NAMES
        pages, quality = load_document_pages(path, pdf_dpi=self.pdf_dpi)
        notes: list[str] = [issue.message for issue in quality.issues]

        if quality.needs_retake and self.skip_models_on_retake:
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
                language_hint=language_hint,
                page_count=len(pages),
                model_a=f"{self.adapter_a.family}:{self.adapter_a.model_id}",
                model_b=f"{self.adapter_b.family}:{self.adapter_b.model_id}",
                quality=quality,
                facts=facts,
                notes=notes,
            )

        reading_a_map = self.adapter_a.read_document(
            pages=pages,
            mode="direct_original",
            language_hint=language_hint,
        )
        reading_b_map = self.adapter_b.read_document(
            pages=pages,
            mode="via_english",
            language_hint=language_hint,
        )
        # Only a PDF typed throughout has text that can show a term is absent. Pages are parted by \f.
        typed = bool(pages) and all(page.layer_text for page in pages)
        facts = verify_dual_readings(
            reading_a_map,
            reading_b_map,
            include_recruiter_facts=use_recruiter,
            page_text="\f".join(page.layer_text for page in pages) if typed else None,
        )

        return DocumentReading(
            language_hint=language_hint,
            page_count=len(pages),
            model_a=f"{self.adapter_a.family}:{self.adapter_a.model_id}",
            model_b=f"{self.adapter_b.family}:{self.adapter_b.model_id}",
            quality=quality,
            facts=facts,
            notes=notes,
        )
