"""A typed PDF's own text shows when a term nobody read is really not there (#93)."""

import io

from PIL import Image
import pymupdf
import pytest

from reader.pipeline import DocumentReaderPipeline
from reader.schema import ALL_FACT_NAMES, RawFactExtraction

HOURS = "Working hours: 8 hours per day"
PAY = "Basic salary: AED 1,800 per month"


class Reader:
    """A stand-in model that reads the hours and the pay, and says the rest is not stated."""

    def __init__(self, family: str, said: dict) -> None:
        self.family, self.model_id, self.said = family, "invented", said

    def read_document(self, pages, mode, language_hint="ar", document_kind="contract"):
        return {name: self.said.get(name) or RawFactExtraction(fact=name, status="not_stated") for name in ALL_FACT_NAMES}


def read(fact: str, value, unit: str, quote: str) -> RawFactExtraction:
    return RawFactExtraction(fact=fact, status="read", value=value, unit=unit, source_text=quote, page=1)


SAID = {
    "daily_hours": read("daily_hours", 8, "hours/day", HOURS),
    "basic_pay": read("basic_pay", 1800, "AED/month", PAY),
}


def picture() -> bytes:
    with io.BytesIO() as stream:
        Image.new("RGB", (400, 600), (230, 230, 225)).save(stream, format="JPEG")
        return stream.getvalue()


def days_off(tmp_path, pages: list, said: dict = SAID, fact: str = "days_off"):
    """Each page is its lines of text, or None for a page that is only a picture."""
    with pymupdf.open() as document:
        for lines in pages:
            page = document.new_page()
            if lines is None:
                page.insert_image(page.rect, stream=picture())
                page.insert_text((72, 800), "Page", fontsize=9)
                continue
            for row, line in enumerate(lines):
                page.insert_text((72, 90 + 24 * row), line, fontsize=12)
        path = tmp_path / "contract.pdf"
        document.save(path)
    pipeline = DocumentReaderPipeline(Reader("one", said), Reader("two", said), skip_models_on_retake=False)
    return next(found for found in pipeline.read(path).facts if found.fact == fact)


TYPED = ["Employment contract", PAY, HOURS, "The contract runs for two years."]


def test_a_typed_contract_that_says_nothing_about_rest_leaves_it_not_stated(tmp_path):
    assert days_off(tmp_path, [TYPED]).status == "not_stated"


@pytest.mark.parametrize("line", [
    "Weekly rest: one day", "Friday is a holiday.", "One day off is given.", "Six days a week.",
    "The worker rests on Sundays.", "The weekend is free.",
])
def test_a_word_for_rest_that_nobody_read_keeps_it_unverified(tmp_path, line):
    assert days_off(tmp_path, [[*TYPED, line]]).status == "cannot_verify"


@pytest.mark.parametrize("pages", [
    [None],
    [TYPED, None],  # an annex that is a scan may hold the rest day
], ids=["a scan", "a scanned annex"])
def test_a_page_that_is_a_picture_keeps_it_unverified(tmp_path, pages):
    assert days_off(tmp_path, pages).status == "cannot_verify"


def test_text_that_does_not_hold_what_the_readers_quoted_is_not_trusted(tmp_path):
    garbled = ["Employment contract", "ylhtnom rep 008,1 DEA :yralas cisaB", HOURS]
    assert days_off(tmp_path, [garbled]).status == "cannot_verify"


def test_a_length_in_bracketed_words_that_the_page_prints_is_kept(tmp_path):
    quote = "The period of this contract is (two years)."
    said = {**SAID, "contract_length_months": read("contract_length_months", 24, "months", quote)}
    lines = [PAY, HOURS, quote]
    assert days_off(tmp_path, [lines], said, "contract_length_months").status == "read"
    assert days_off(tmp_path, [None], said, "contract_length_months").status == "cannot_verify"
    assert days_off(tmp_path, [[PAY, HOURS]], said, "contract_length_months").status == "cannot_verify"
