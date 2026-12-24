"""The sample papers, the table and the data agree, and each pair shows what the table says (#110).

Stand-in readers answer with what data.json says is written on each paper, so this checks the
papers' way through the service and the comparison, not how well a model reads them.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
from threading import Thread
import unicodedata
import unittest
from urllib.request import Request, urlopen

from PIL import ImageChops
import pymupdf

from api.check_server import CheckServer, DEFAULT_ORIGIN, MESSAGE_CHECK_PATH, PATH
from api.formats import FACT_NAMES
from api.reading_service import CheckReaders
from samples import draw

DATA = draw.load()
NOTICE = DATA["notice"]
LIMIT_BYTES = 10 * 1024 * 1024


def reading(paper: dict, pages: int) -> dict:
    """What a reader that reads the paper correctly would answer."""
    facts, page, stated = [], 1, {}
    for line in paper["lines"]:
        if "last_page" in line:
            page = pages
        if "t" in line:
            stated[line["t"]] = (line, page)
    for name in FACT_NAMES:
        line, number = stated.get(name, (None, None))
        unclear = bool(line and line.get("unclear"))
        value = line.get("v") if line else None
        facts.append({
            "fact": name,
            "status": "cannot_verify" if unclear else "read" if line else "not_stated",
            "value": value, "unit": line.get("u") if line else None,
            "source_text": line["s"] if line and not unclear else None,
            "page": number if line and not unclear else None, "reading_a": value, "reading_b": value,
        })
    return {
        "language_hint": paper.get("language", "en"), "page_count": pages, "model_a": "sample:a",
        "model_b": "sample:b", "quality": {"needs_retake": False, "page_count": pages, "issues": []},
        "facts": facts, "notes": [],
    }


def verdicts(rows: list[dict]) -> dict[str, str]:
    """The rows a visitor would notice, in the table's words."""
    found = {}
    for row in rows:
        stated = (row["promise"]["status"] == "read", row["contract"]["status"] == "read")
        if row["status"] == "changed":
            direction = row["change_direction"]
            found[row["fact"]] = "changed" if direction == "undetermined" else direction
        elif row["status"] == "cannot_verify":
            found[row["fact"]] = "cannot_verify"
        elif row["status"] == "missing" and any(stated):
            found[row["fact"]] = "only_in_offer" if stated[0] else "only_in_contract"
    return found


@contextlib.contextmanager
def service(readers: CheckReaders):
    server = CheckServer(("127.0.0.1", 0), readers, frozenset({DEFAULT_ORIGIN}))
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    with contextlib.redirect_stderr(io.StringIO()):
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


def post(address: str, fields: list[tuple[str, str | None, bytes]]) -> tuple[int, dict]:
    boundary = "samedeal-sample"
    body = b""
    for name, filename, contents in fields:
        head = f'Content-Disposition: form-data; name="{name}"' + (f'; filename="{filename}"' if filename else "")
        body += f"--{boundary}\r\n{head}\r\n\r\n".encode() + contents + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    request = Request(address, data=body, method="POST", headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}", "Origin": DEFAULT_ORIGIN,
    })
    with urlopen(request, timeout=120) as response:
        return response.status, json.loads(response.read())


class SamplePapersTests(unittest.TestCase):
    def test_the_files_show_what_this_data_draws(self):
        expected = {paper["file"] for paper in draw.papers(DATA)} | {message["file"] for message in DATA["messages"]}
        on_disk = {path.name for path in draw.SAMPLES.iterdir() if path.suffix in (".pdf", ".png", ".txt")}
        self.assertEqual(on_disk, expected, "a file nobody draws, or one not drawn yet")
        self.assertLess(sum((draw.SAMPLES / name).stat().st_size for name in expected), LIMIT_BYTES)
        drawn = {paper["file"]: draw.contents(paper, NOTICE) for paper in draw.papers(DATA)}
        drawn.update({message["file"]: (message["text"] + "\n").encode("utf-8") for message in DATA["messages"]})
        for name, made in drawn.items():
            with self.subTest(name):
                self.assertTrue(draw.same_drawing(name, (draw.SAMPLES / name).read_bytes(), made), "run python -m samples.draw")

    def test_a_changed_line_is_seen_in_a_paper_and_in_a_picture(self):
        for style in ("letter", "chat"):
            paper = next(paper for paper in draw.papers(DATA) if paper["style"] == style)
            changed = json.loads(json.dumps(paper))
            line = next(line for line in changed["lines"] if "s" in line)
            line["s"] += " And one more thing."
            with self.subTest(style):
                self.assertFalse(draw.same_drawing(
                    paper["file"], draw.contents(paper, NOTICE), draw.contents(changed, NOTICE)))

    def test_one_changed_digit_is_seen_without_the_words(self):
        for style in ("letter", "chat", "long"):
            paper = next(paper for paper in draw.papers(DATA) if paper["style"] == style)
            changed = json.loads(json.dumps(paper))
            line = next(line for line in changed["lines"] if re.search("[0-9]", line.get("s", "")))
            figure = re.search("[0-9]", line["s"])
            other = "8" if figure.group() != "8" else "3"
            line["s"] = line["s"][:figure.start()] + other + line["s"][figure.end():]
            first, second = draw.contents(paper, NOTICE), draw.contents(changed, NOTICE)
            with self.subTest(style):
                self.assertFalse(draw.same_drawing(paper["file"], first, second))
                # The picture alone must show it: a PNG has no words to compare.
                pages = zip(draw._shows(paper["file"], first)[1], draw._shows(paper["file"], second)[1])
                self.assertGreater(
                    max(sum(ImageChops.difference(one, two).histogram()[65:]) for one, two in pages),
                    draw.MOST_STRAY_PIXELS)

    def test_the_table_is_the_one_drawn_from_this_data(self):
        table = (draw.SAMPLES / "README.md").read_text(encoding="utf-8")
        self.assertEqual(table, draw.readme(DATA), "run python -m samples.draw")
        self.assertIn("live models have not read these papers yet", table)

    def test_there_is_what_the_ticket_asks_for(self):
        self.assertGreaterEqual(len(DATA["pairs"]), 8)
        self.assertEqual([bool(message["signs"]) for message in DATA["messages"]], [True, True, False, False])
        self.assertIn("invented", NOTICE.lower())

    def test_every_page_of_every_pdf_says_invented_and_holds_its_lines(self):
        def plain(text: str) -> str:
            return " ".join(unicodedata.normalize("NFKC", text).split())

        for paper in draw.papers(DATA):
            if not paper["file"].endswith(".pdf"):
                continue
            with self.subTest(paper["file"]), pymupdf.open(draw.SAMPLES / paper["file"]) as document:
                pages = [plain(page.get_text()) for page in document]
                self.assertEqual(len(pages), draw.LONG_PAGES if paper["style"] == "long" else 1)
                for page in pages:
                    self.assertIn("INVENTED SAMPLE", page)
                if paper.get("language") != "ar":  # Arabic comes back reshaped; the drawing test covers it
                    everything = " ".join(pages)
                    for line in paper["lines"]:
                        if "s" in line:
                            self.assertIn(plain(line["s"]), everything)

    def test_the_change_in_the_long_contract_is_on_its_last_page_only(self):
        paper = next(pair["contract"] for pair in DATA["pairs"] if pair["contract"]["style"] == "long")
        with pymupdf.open(draw.SAMPLES / paper["file"]) as document:
            holding = [number for number, page in enumerate(document, start=1) if "1,700" in page.get_text()]
        self.assertEqual(holding, [draw.LONG_PAGES])

    def test_every_pair_through_the_service_shows_what_the_table_says(self):
        for pair in DATA["pairs"]:
            with self.subTest(pair["id"]):
                files = {side: (draw.SAMPLES / pair[side]["file"]).read_bytes() for side in ("offer", "contract")}
                asked = []

                def reader(side: str):
                    def read(path, *args, **kwargs):
                        # The service trims the newline after a PDF's last line.
                        self.assertEqual(path.read_bytes().rstrip(), files[side].rstrip(), "another file was read")
                        asked.append(side)
                        pages = draw.LONG_PAGES if pair[side]["style"] == "long" else 1
                        return reading(pair[side], pages)
                    return read

                with service(CheckReaders(reader("offer"), reader("contract"), invented=True)) as address:
                    status, result = post(address + PATH, [
                        ("promise_file", pair["offer"]["file"], files["offer"]),
                        ("contract_file", pair["contract"]["file"], files["contract"]),
                    ])
                self.assertEqual(status, 200)
                self.assertEqual(sorted(asked), ["contract", "offer"])
                self.assertEqual(verdicts(result["facts"]), pair["shows"])
                self.assertEqual(sorted(warning["fact"] for warning in result["warnings"]), sorted(pair["warnings"]))

    def test_every_message_gets_the_signs_the_table_says_from_our_own_rules(self):
        def unused(*args, **kwargs):
            self.fail("A message check ran a document reader")

        with service(CheckReaders(unused, unused)) as address:
            for message in DATA["messages"]:
                with self.subTest(message["file"]):
                    status, result = post(address + MESSAGE_CHECK_PATH, [
                        ("message_text", None, (draw.SAMPLES / message["file"]).read_bytes()),
                        ("consent", None, b"false"),
                    ])
                    self.assertEqual(status, 200)
                    self.assertEqual(sorted(warning["code"] for warning in result["warnings"]
                                            if warning.get("kind") != "missing_information"), message["signs"])


if __name__ == "__main__":
    unittest.main()
