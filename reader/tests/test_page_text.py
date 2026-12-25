"""A typed PDF's own text shows when a term nobody read is really not there (#93)."""

import io

from PIL import Image
import pymupdf
import pytest

from reader.pipeline import DocumentReaderPipeline
from reader.preprocess import _layer_text
from reader.schema import ALL_FACT_NAMES, RawFactExtraction
from reader.verifier import _trusted_text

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


def days_off(tmp_path, pages: list, said: dict = SAID):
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
    return next(found for found in pipeline.read(path).facts if found.fact == "days_off")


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


@pytest.mark.parametrize("line", [
    "One day of paid leave is given every seven days.", "The worker rests one day in seven.",
    "Working days: 26 per month.", "Duty is Sun-Thu.", "Fri. is free.", "Weekoff as per roster.",
    "A day is given every two weeks.", "You work 6 days each month in turn.",
])
def test_other_ways_of_writing_a_rest_day(tmp_path, line):
    assert days_off(tmp_path, [[*TYPED, line]]).status == "cannot_verify"


@pytest.mark.parametrize("text", [
    "The pay is fixed. \u0938\u093e\u092a\u094d\u0924\u093e\u0939\u093f\u0915",
    "The pay is fixed. \u064a\u0648\u0645",
    "Le salaire est fixe. Repos le dimanche.",
    "The pay is fixed. \ufffd\ufffd",
    "The pay is fixed.\f\u00b7\u00b7\u00b7 \u00b7\u00b7",
], ids=["Hindi", "Arabic", "French", "unreadable letters", "an unreadable annex"])
def test_only_english_text_is_trusted(text):
    quote = text.split(".")[0]
    said = {"basic_pay": read("basic_pay", 1800, "AED/month", quote)}
    assert _trusted_text(text, (said, said)) is None
    assert _trusted_text("The pay is fixed.", (
        {"basic_pay": read("basic_pay", 1800, "AED/month", "The pay is fixed")}, {},
    )) == "the pay is fixed."


def test_a_bare_number_does_not_show_that_the_text_reads_right():
    said = {"daily_hours": read("daily_hours", 8, "hours/day", "8")}
    assert _trusted_text("The day is 8 hours of work.", (said, said)) is None


def _narrow_wide_picture(page):
    page.insert_image(pymupdf.Rect(72, 400, 532, 460), stream=picture(), keep_proportion=False)


def _curves(page):
    for step in range(12):
        page.draw_circle((100 + step * 20, 500), 6)


def _note(page):
    page.add_freetext_annot(pymupdf.Rect(72, 500, 300, 540), "see overleaf")


@pytest.mark.parametrize("add", [_narrow_wide_picture, _curves, _note], ids=["a picture line", "drawn strokes", "a note"])
def test_a_page_that_may_say_more_than_its_text_is_not_trusted(add):
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 90), "The pay is fixed.")
        assert _layer_text(page)
        add(page)
        assert _layer_text(page) is None


@pytest.mark.parametrize("line", [
    "Monthly leave: 4 days", "4 days leave in a month.", "One leave after six days of service.",
    "Restday as agreed.", "48 hrs/wk.", "6 days/month.", "Paid biweekly.", "Duty Mo-Sa.", "Leave every (7) days.",
])
def test_shorter_ways_of_writing_a_rest_day(tmp_path, line):
    assert days_off(tmp_path, [[*TYPED, line]]).status == "cannot_verify"


def test_control_codes_a_broken_font_leaves_are_not_trusted():
    said = {"basic_pay": read("basic_pay", 1800, "AED/month", "The pay is fixed")}
    assert _trusted_text("The pay is fixed. \x01\x02 of", (said, said)) is None
    assert _trusted_text("\uf0b7 The pay is fixed.", (said, said)) is not None


@pytest.mark.parametrize("top, trusted", [(20, True), (400, False)], ids=["a logo at the top", "a small picture in the body"])
def test_a_small_picture_counts_only_outside_the_margins(top, trusted):
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 200), "The pay is fixed.")
        page.insert_image(pymupdf.Rect(72, top, 172, top + 30), stream=picture(), keep_proportion=False)
        assert bool(_layer_text(page)) is trusted
