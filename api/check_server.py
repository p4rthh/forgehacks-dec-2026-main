"""SameDeal multipart check service for the local app."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass
from email import policy
from email.message import Message
from email.parser import BytesParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import selectors
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Callable, Mapping
from urllib.error import URLError
from urllib.parse import urlsplit

from agent import config as agent_config
from api.case_brief import (
    CASE_BRIEF_PATH, MAX_BRIEF_BYTES, CaseBriefError, CaseBriefs, briefs_from_env, read_request,
)
from api.checks import check_readings
from api.formats import FACT_NAMES, RECRUITER_FACT_NAMES, CheckResult, DocumentReading, Documents
from api.job_market import (
    JOB_MARKET_PATH, MAX_REQUEST_BYTES, JobMarketInputError, job_market_from_env, parse_request,
)
from api.limits import (
    GEMINI_CALLS_PER_CHECK, GEMINI_WAIT_SECONDS, Limits, MinuteBudget, Places, UploadBudget, limits_from_env,
    visitor_key,
)
from api.readings_cache import CACHE_DIRECTORY, ReadingsCache, demo_inputs
from api.reading_service import CheckReaders, ReaderUnavailable, backup_enabled, check_deadline, gemini_places, configured_readers
from api.upload_folder import UploadFolder
from api.scam_check import MessageCheckResult, check_message
from reader.env import get_backend_api_key

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_BODY_BYTES = 2 * MAX_FILE_BYTES + 64 * 1024
MAX_PDF_PAGES = 20
MAX_PAGE_PIXELS = 20_000_000
# The largest picture that is taken, about a 50 MP phone camera. Above MAX_PAGE_PIXELS it is made smaller.
MAX_INPUT_PIXELS = 52_000_000
# Far more than any offer message, and little enough to be read in the time a check has.
MAX_TEXT_CHARS = 20_000
# A job title alone is not a term: a CV or a business card has one too.
CONTRACT_TERMS = frozenset(FACT_NAMES) - {"job_title"}
# The verifier marks these "cannot_verify" when both readers are silent about them
# (every contract has a line for pay and length), so that status alone is no sighting.
# A reader's own "cannot verify" with no value and no quote looks the same and does not
# count either; that only matters when no other term was found in the whole file.
# So is a recruiter fact a reader never answered (#91).
MARKED_WHEN_SILENT = frozenset(
    {"basic_pay", "total_pay", "job_title", "contract_length_months", *RECRUITER_FACT_NAMES}
)
CONVERT_SECONDS = 20
# The first bytes of an ISO media file name its kind. These are still pictures in HEIF;
# the image sequences (msf1, hevc, hevx) are moving pictures and are not taken.
HEIF_BRANDS = {b"heic", b"heix", b"heim", b"heis", b"mif1", b"heif"}
# One picture is converted at a time, so large ones cannot add up in memory.
CONVERT_LOCK = Lock()
MIN_PHOTO_LONG_SIDE = 900
UPLOAD_IDLE_SECONDS = 20
# The idle limit alone lets a trickling upload hold its connection for ever. After the grace
# period a body must average this rate, and none may take longer than the maximum.
UPLOAD_GRACE_SECONDS = 30
UPLOAD_MIN_BYTES_PER_SECOND = 8 * 1024
UPLOAD_MAX_SECONDS = 300
# An average alone lets a caller send most of an upload fast, then hold its share with a byte now
# and then. So after the grace period each window of this length must bring this much too.
UPLOAD_STALL_WINDOW_SECONDS = 30
UPLOAD_STALL_BYTES_PER_SECOND = 2 * 1024
CHECK_TIMEOUT_SECONDS = 145
# A normal four-page contract opens and draws in about a second.
PDF_CHECK_SECONDS = 20
REPO_ROOT = Path(__file__).resolve().parent.parent
REJECT_DRAIN_BYTES = 64 * 1024
REJECT_DRAIN_SECONDS = 0.25
PATH = "/api/checks"
MESSAGE_CHECK_PATH = "/api/message-check"
HEALTH_PATH = "/healthz"
DEFAULT_ORIGIN = "http://localhost:3000"
ROUTES = (PATH, MESSAGE_CHECK_PATH, JOB_MARKET_PATH, CASE_BRIEF_PATH)
FIELDS = {"promise_text", "promise_file", "contract_file"}
MESSAGE_CHECK_FIELDS = {"message_text", "message_file", "consent"}


class CheckError(Exception):
    def __init__(self, code: str, status: HTTPStatus, details: dict | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.details = details or {}


@dataclass(frozen=True)
class Upload:
    contents: bytes
    extension: str
    pdf_issues: tuple[dict, ...] = ()


def _parse_form(content_type: str, body: bytes, *, fields: set[str] = FIELDS) -> dict[str, bytes]:
    media = re.fullmatch(
        r'multipart/form-data\s*;\s*boundary=(?:"([A-Za-z0-9\x27()+_,./:=? -]{1,70})"|([A-Za-z0-9\x27()+_,./:=?-]{1,70}))',
        content_type,
        flags=re.IGNORECASE,
    )
    if media is None:
        raise CheckError("unsupported_media_type", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
    message = BytesParser(policy=policy.default).parsebytes(
        b"Content-Type: " + content_type.encode("ascii") + b"\r\n\r\n" + body
    )
    if not message.is_multipart() or message.defects:
        raise CheckError("invalid_multipart", HTTPStatus.BAD_REQUEST)

    parts: dict[str, bytes] = {}
    for part in message.iter_parts():
        field = part.get_param("name", header="content-disposition")
        if (
            part.get_content_disposition() != "form-data"
            or field not in fields or field in parts or part.is_multipart()
            or len(part.get_all("Content-Disposition", [])) != 1
            or part.get("Content-Transfer-Encoding") is not None
        ):
            raise CheckError("invalid_multipart", HTTPStatus.BAD_REQUEST)
        contents = part.get_payload(decode=True)
        if contents is None or part.defects:
            raise CheckError("invalid_multipart", HTTPStatus.BAD_REQUEST)
        if len(contents) > MAX_FILE_BYTES:
            raise CheckError("file_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        parts[field] = contents
    return parts


def _validate_pdf(contents: bytes) -> None:
    import pymupdf

    from reader.preprocess import page_shrink

    # The library "repairs" a damaged file and draws whatever was lost as blank pages, which
    # reads as a contract that leaves things out. So a file that needs repair is refused. A file
    # that stopped partway can still open without one, so it must also end with this marker.
    tail = contents.rstrip(b" \t\r\n\x0c\x00\x04")
    if not tail.endswith(b"%%EOF") or len(tail) <= 5 or tail[-6:-5] not in b" \t\r\n\x0c":
        raise CheckError("invalid_pdf", HTTPStatus.UNPROCESSABLE_ENTITY)
    try:
        pymupdf.TOOLS.reset_mupdf_warnings()
        # Without the padding some senders add, which alone would make the library repair.
        with pymupdf.open(stream=tail + b"\n", filetype="pdf") as document:
            if document.needs_pass:
                raise CheckError("password_protected_pdf", HTTPStatus.UNPROCESSABLE_ENTITY)
            if document.page_count == 0:
                raise CheckError("invalid_pdf", HTTPStatus.UNPROCESSABLE_ENTITY)
            if document.page_count > MAX_PDF_PAGES:
                raise CheckError("too_many_pages", HTTPStatus.UNPROCESSABLE_ENTITY)
            for page in document:
                # A large page is drawn smaller; only a shape that cannot be is refused.
                try:
                    page_shrink(page.rect.width, page.rect.height, document.page_count)
                except (ValueError, OverflowError):
                    raise CheckError("image_size_limit", HTTPStatus.REQUEST_ENTITY_TOO_LARGE) from None
                page.read_contents()  # some damage only shows once the page itself is read
            # A garbled page is not "repaired": the library only warns that it stopped reading it.
            if document.is_repaired or "treating as end of file" in pymupdf.TOOLS.mupdf_warnings():
                raise CheckError("invalid_pdf", HTTPStatus.UNPROCESSABLE_ENTITY)
    # FzErrorBase is the library's own family of errors, and is not a RuntimeError.
    except (RuntimeError, ValueError, OSError, OverflowError, pymupdf.mupdf.FzErrorBase):
        raise CheckError("invalid_pdf", HTTPStatus.UNPROCESSABLE_ENTITY) from None


def _validate_image(contents: bytes, expected: str) -> tuple[int, int]:
    from PIL import Image

    try:
        with Image.open(io.BytesIO(contents), formats=[expected]) as image:
            if image.width * image.height > MAX_PAGE_PIXELS:
                raise CheckError("image_size_limit", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            if getattr(image, "n_frames", 1) != 1:
                raise CheckError("unsupported_file_type", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            image.load()
            return image.size
    except Image.DecompressionBombError:
        raise CheckError("image_size_limit", HTTPStatus.REQUEST_ENTITY_TOO_LARGE) from None
    except (OSError, ValueError, SyntaxError):
        raise CheckError("invalid_image", HTTPStatus.UNPROCESSABLE_ENTITY) from None


def _needs_converting(contents: bytes) -> bool:
    """True for a picture that is not passed on as it is."""
    from PIL import Image

    if contents[:4] == b"RIFF" and contents[8:12] == b"WEBP":
        return True
    if contents[:6] in (b"GIF87a", b"GIF89a"):
        return True
    if contents[4:8] == b"ftyp" and contents[8:12] in HEIF_BRANDS:
        return True
    if not contents.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        return False
    try:
        with Image.open(io.BytesIO(contents), formats=["PNG", "JPEG"]) as image:
            # Many phones add a second small picture to a JPEG (HDR, depth). Only the photo is kept.
            return image.format == "MPO" or image.width * image.height > MAX_PAGE_PIXELS
    except Image.DecompressionBombError:
        raise CheckError("image_size_limit", HTTPStatus.REQUEST_ENTITY_TOO_LARGE) from None
    except (OSError, ValueError, SyntaxError):
        return False  # _validate_image names what is wrong


def _convert(contents: bytes) -> bytes:
    """Turn a picture into a JPEG the readers take, in a process that can be stopped."""
    try:
        with CONVERT_LOCK:
            done = subprocess.run(
                [sys.executable, "-m", "api.convert"], input=contents,
                capture_output=True, timeout=CONVERT_SECONDS, cwd=REPO_ROOT,
            )
    except subprocess.TimeoutExpired:
        raise CheckError("invalid_image", HTTPStatus.UNPROCESSABLE_ENTITY) from None
    if done.returncode == 0:
        return done.stdout
    refusals = {
        "image_size_limit": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        "unsupported_file_type": HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
    }
    try:
        code = json.loads(done.stdout)["error"]
    except (ValueError, KeyError, TypeError):
        code = "invalid_image"  # the decoder crashed on it
    raise CheckError(code, refusals.get(code, HTTPStatus.UNPROCESSABLE_ENTITY))


# Word, Excel and PowerPoint (old and new), OpenDocument, Pages and rich text: none has pages to draw.
OFFICE_STARTS = (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", b"{\\rtf")
# Names a zip file lists in plain bytes; nothing is unpacked to find them.
OFFICE_ZIP_NAMES = (
    b"word/document.xml", b"xl/workbook.xml", b"ppt/presentation.xml",
    b"application/vnd.oasis.opendocument", b"Index/Document.iwa",
)
# How far from either end of a PDF stray bytes are looked past, as other programs do.
PDF_STRAY_BYTES = 1024
# Words of a PDF's own structure, as whole words however the file lays out its whitespace.
PDF_PARTS = re.compile(rb"(?<![A-Za-z])(?:obj|trailer|(?:start)?xref)(?![A-Za-z])")


def _is_office_file(contents: bytes) -> bool:
    if contents.startswith(OFFICE_STARTS):
        return True
    return contents.startswith(b"PK\x03\x04") and any(name in contents for name in OFFICE_ZIP_NAMES)


def _pdf_without_stray_bytes(contents: bytes) -> bytes | None:
    """The PDF in this file, without a few bytes a mail program or scanner put around it.

    None when the file is no PDF, such as a note that only mentions "%PDF-" further in. A file cut
    short is left as it is, and refused later.
    """
    start = contents.find(b"%PDF-", 0, PDF_STRAY_BYTES + len(b"%PDF-"))
    if start < 0 or contents.startswith((b"\x89PNG", b"\xff\xd8", b"GIF8", b"RIFF", b"PK")) or contents[4:8] == b"ftyp":
        return None
    # Words before the mark and nothing a PDF is made of after it: a text file, not a damaged PDF.
    if start and not PDF_PARTS.search(contents, start) and b"%%EOF" not in contents:
        return None
    contents = contents[start:]
    end = contents.rfind(b"%%EOF")
    if end >= 0:
        after = contents[end + 5:]
        # An update to the file that broke off has PDF parts in it: that is not a stray byte.
        if len(after) <= PDF_STRAY_BYTES and not PDF_PARTS.search(after):
            contents = contents[:end + 5]
    return contents


def _upload(contents: bytes, *, allow_pdf: bool, document: str) -> Upload:
    if not contents:
        raise CheckError("empty_file", HTTPStatus.BAD_REQUEST)
    # First, so that a PDF stored inside a Word file is not taken out of it.
    if _is_office_file(contents):
        raise CheckError("office_file", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
    if allow_pdf and (pdf := _pdf_without_stray_bytes(contents)) is not None:
        return Upload(pdf, ".pdf", _check_pdf(pdf, document))
    if _needs_converting(contents):
        contents = _convert(contents)
    if contents.startswith(b"\x89PNG\r\n\x1a\n"):
        kind, suffix = "PNG", ".png"
    elif contents.startswith(b"\xff\xd8\xff"):
        kind, suffix = "JPEG", ".jpg"
    else:
        raise CheckError("unsupported_file_type", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
    width, height = _validate_image(contents, kind)
    if max(width, height) < MIN_PHOTO_LONG_SIDE:
        raise CheckError("needs_retake", HTTPStatus.UNPROCESSABLE_ENTITY, {
            "needs_retake": True,
            "issues": [{
                "code": "low_resolution", "document": document, "page": 1,
                "message": "Retake the photo with at least 900 pixels on its longer side.",
                "details": {"reason": "too_small", "width": width, "height": height, "min_long_side": MIN_PHOTO_LONG_SIDE},
            }],
        })
    return Upload(contents, suffix)


def _normalize_issue(
    document: str,
    *,
    code: object,
    page: object,
    message: object,
    details: object,
) -> dict[str, object]:
    normalized_code = code if isinstance(code, str) and code else "unreadable_file"
    normalized_page = page if isinstance(page, int) and not isinstance(page, bool) and page >= 1 else 1
    normalized_message = (
        message.strip()
        if isinstance(message, str) and message.strip()
        else "Retake the photo so all text is clear and complete."
    )
    normalized_details = dict(details) if isinstance(details, dict) else {}
    return {
        "code": normalized_code,
        "document": document,
        "page": normalized_page,
        "message": normalized_message,
        "details": normalized_details,
    }


def _reading_retake_issues(document: str, reading: DocumentReading) -> list[dict[str, object]]:
    quality = reading.get("quality")
    if not isinstance(quality, dict) or not quality.get("needs_retake"):
        return []
    raw_issues = quality.get("issues")
    issues: list[dict[str, object]] = []
    if isinstance(raw_issues, list):
        for item in raw_issues:
            if not isinstance(item, dict):
                continue
            issues.append(_normalize_issue(
                document,
                code=item.get("code"),
                page=item.get("page"),
                message=item.get("message"),
                details=item.get("details"),
            ))
    if not issues:
        issues.append(_normalize_issue(document, code=None, page=1, message=None, details={}))
    return issues


def _check_pdf(contents: bytes, document: str) -> tuple[dict, ...]:
    """Open and draw a PDF in a process that can be stopped, and return its page problems.

    A PDF of a few kilobytes can take hours to draw, and a thread cannot be stopped.
    """
    try:
        done = subprocess.run(
            [sys.executable, "-m", "api.pdf_check", document], input=contents,
            capture_output=True, timeout=PDF_CHECK_SECONDS, cwd=REPO_ROOT,
        )
        result = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        # Too slow to draw, which is not the same as damaged.
        raise CheckError("pdf_too_slow", HTTPStatus.UNPROCESSABLE_ENTITY) from None
    except ValueError:  # the PDF library crashed on it
        raise CheckError("invalid_pdf", HTTPStatus.UNPROCESSABLE_ENTITY) from None
    if "error" in result:
        raise CheckError(result["error"], HTTPStatus(result["status"]))
    return tuple(result["issues"])


def _pdf_page_issues(contents: bytes, *, document: str) -> list[dict[str, object]]:
    """Runs inside api.pdf_check."""
    import pymupdf
    from PIL import Image

    from reader.preprocess import check_page_quality, draw_page

    raw_issues = []
    with pymupdf.open(stream=contents, filetype="pdf") as doc:
        total_pages = doc.page_count
        for idx, page in enumerate(doc, start=1):
            pix = draw_page(page, total_pages)
            pil_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            pdf_text = (page.get_text("text").strip() or None) if total_pages == 1 else None
            raw_issues.extend(check_page_quality(
                pil_img, idx, total_pages=total_pages,
                check_completeness=document == "contract", pdf_page_text=pdf_text,
            ))
    return _as_issues(document, raw_issues)


def _offline_retake_issues(upload: Upload, *, document: str) -> list[dict[str, object]]:
    if upload.extension == ".pdf":
        return list(upload.pdf_issues)

    from PIL import Image, ImageOps

    from reader.preprocess import check_page_quality

    with Image.open(io.BytesIO(upload.contents)) as raw_img:
        pil_img = ImageOps.exif_transpose(raw_img)
        raw_issues = check_page_quality(
            pil_img, 1, total_pages=1, check_completeness=document == "contract",
        )
    return _as_issues(document, raw_issues)


def _as_issues(document: str, raw_issues: list) -> list[dict[str, object]]:
    return [
        _normalize_issue(
            document,
            code=issue.code,
            page=issue.page,
            message=issue.message,
            details=issue.details,
        )
        for issue in raw_issues
    ]


def _raise_if_retake(issues: list[dict[str, object]]) -> None:
    if issues:
        raise CheckError("needs_retake", HTTPStatus.UNPROCESSABLE_ENTITY, {
            "needs_retake": True,
            "issues": issues,
        })


def _states_any(reading: DocumentReading, names: frozenset[str] | None = None) -> bool:
    """True when a reader found one of these terms, even one it could not settle."""
    return any(
        fact["status"] != "not_stated" and (names is None or fact["fact"] in names) and (
            fact["fact"] not in MARKED_WHEN_SILENT
            or any(fact[key] is not None for key in ("source_text", "reading_a", "reading_b"))
        )
        for fact in reading["facts"]
    )


def _read_file(
    upload: Upload, reader: Callable[[Path], DocumentReading], folder: UploadFolder | None = None,
) -> DocumentReading:
    with TemporaryDirectory(prefix="samedeal-", dir=None if folder is None else folder.path) as directory:
        path = Path(directory) / ("upload" + upload.extension)
        path.write_bytes(upload.contents)
        return reader(path)


class VisitorGone(Exception):
    """The caller closed the connection: there is nobody to read for."""


def _run_check(
    parts: dict[str, bytes], readers: CheckReaders, cache: ReadingsCache | None = None,
    *, deadline: float | None = None, before_live: Callable[[], None] | None = None,
    folder: UploadFolder | None = None, gemini: MinuteBudget | None = None,
    gone: Callable[[], bool] | None = None,
) -> CheckResult:
    if "contract_file" not in parts:
        raise CheckError("missing_contract_file", HTTPStatus.BAD_REQUEST)
    if ("promise_text" in parts) == ("promise_file" in parts):
        raise CheckError("exactly_one_promise_required", HTTPStatus.BAD_REQUEST)

    counted = False
    places: Places | None = None

    def read(kind: str, contents: bytes, callback: Callable[[], DocumentReading]) -> DocumentReading:
        def before_deadline() -> DocumentReading:
            nonlocal counted, places
            if deadline is not None and monotonic() >= deadline:
                raise TimeoutError
            if gone is not None and gone():
                raise VisitorGone
            # Only a check that reaches a reader counts: not a refused upload or a cached reading.
            if before_live is not None and not counted:
                # Both Gemini requests are held before anything is read or spent.
                if gemini is not None:
                    wait = 0.0 if backup_enabled() else GEMINI_WAIT_SECONDS
                    if deadline is not None:
                        wait = min(wait, deadline - monotonic())
                    places = gemini.hold(GEMINI_CALLS_PER_CHECK, wait)
                    if places is None:
                        raise CheckError("service_busy", HTTPStatus.SERVICE_UNAVAILABLE)
                    # The visitor may have left while the check waited: read and count nothing.
                    if gone is not None and gone():
                        places.release()
                        raise VisitorGone
                before_live()
                counted = True
            token = check_deadline.set(deadline)
            held = gemini_places.set(places)
            try:
                return callback()
            finally:
                gemini_places.reset(held)
                check_deadline.reset(token)

        return cache.read(kind, contents, before_deadline) if cache is not None else before_deadline()

    contract = _upload(parts["contract_file"], allow_pdf=True, document="contract")
    promise: Upload | None = None
    promise_text: str | None = None
    if "promise_file" in parts:
        promise = _upload(parts["promise_file"], allow_pdf=True, document="promise")
    else:
        try:
            promise_text = parts["promise_text"].decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").strip()
        except UnicodeDecodeError:
            raise CheckError("invalid_promise_text", HTTPStatus.BAD_REQUEST) from None
        if not promise_text:
            raise CheckError("empty_promise_text", HTTPStatus.BAD_REQUEST)
        if len(promise_text) > MAX_TEXT_CHARS:
            raise CheckError("text_too_long", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)

    retake_issues: list[dict[str, object]] = []
    if promise is not None:
        retake_issues.extend(_offline_retake_issues(promise, document="promise"))
    retake_issues.extend(_offline_retake_issues(contract, document="contract"))
    _raise_if_retake(retake_issues)

    def captured():
        # The agent needs each reader's own words; without it nothing is wrapped.
        if readers.agent is None:
            return nullcontext({})
        from agent.capture import capture

        return capture()

    try:
        with captured() as promise_readings:
            if promise is not None:
                promise_reading = read("promise", promise.contents,
                                       lambda: _read_file(promise, lambda path: readers.promise(path=path), folder))
            else:
                assert promise_text is not None
                promise_reading = read("promise", promise_text.encode(), lambda: readers.promise(text=promise_text))
        _raise_if_retake(_reading_retake_issues("promise", promise_reading))
        # A table of "missing" rows would look like a finding. With nothing to compare, say so instead.
        if not _states_any(promise_reading):
            raise CheckError("no_terms_in_promise", HTTPStatus.UNPROCESSABLE_ENTITY)

        with captured() as contract_readings:
            contract_reading = read("contract", contract.contents, lambda: _read_file(contract, readers.contract, folder))
    finally:
        if places is not None:
            places.release()  # no model is asked after the two readings
    _raise_if_retake(_reading_retake_issues("contract", contract_reading))
    if not _states_any(contract_reading, CONTRACT_TERMS):
        raise CheckError("not_a_contract", HTTPStatus.UNPROCESSABLE_ENTITY)

    trace, next_steps = [], []
    if readers.agent is not None:
        promise_reading, contract_reading, trace, next_steps = readers.agent(
            promise_reading=promise_reading,
            contract_reading=contract_reading,
            promise_readings=promise_readings,
            contract_readings=contract_readings,
            promise_file=None if promise is None else (promise.contents, promise.extension),
            promise_text=promise_text,
            contract_file=(contract.contents, contract.extension),
            deadline=deadline,
        )

    documents: Documents = {
        "promise": {"language": promise_reading["language_hint"], "text": ""},
        "contract": {"language": contract_reading["language_hint"], "text": ""},
    }
    result = check_readings(promise_reading, contract_reading, documents, invented=readers.invented)
    if trace:
        result["agent_trace"] = trace
    if readers.agent is not None:
        from agent.next_steps import complete

        # What the comparison leaves open, and the recruiter's name and licence, get a step too.
        next_steps = complete(next_steps, result)
    if next_steps:
        result["next_steps"] = next_steps
    return result


def _run_message_check(
    parts: dict[str, bytes], *, fixture_mode: bool = False, before_live: Callable[[], None] | None = None,
) -> MessageCheckResult:
    if ("message_text" in parts) == ("message_file" in parts) or "consent" not in parts:
        raise CheckError("exactly_one_message_and_consent_required", HTTPStatus.BAD_REQUEST)
    consent = parts["consent"].decode("ascii", "replace").strip().lower()
    if consent not in ("true", "false"):
        raise CheckError("invalid_consent", HTTPStatus.BAD_REQUEST)
    if "message_text" in parts:
        try:
            text = parts["message_text"].decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").strip()
        except UnicodeDecodeError:
            raise CheckError("invalid_message_text", HTTPStatus.BAD_REQUEST) from None
        if not text:
            raise CheckError("empty_message_text", HTTPStatus.BAD_REQUEST)
        if len(text) > MAX_TEXT_CHARS:
            raise CheckError("text_too_long", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        if before_live is not None and consent == "true" and not fixture_mode:
            before_live()
        return check_message(text, consent=consent == "true", fixture_mode=fixture_mode)
    upload = _upload(parts["message_file"], allow_pdf=False, document="message")
    mime = "image/png" if upload.extension == ".png" else "image/jpeg"
    if before_live is not None and consent == "true" and not fixture_mode:
        before_live()
    return check_message("", consent=consent == "true", image=upload.contents, image_mime=mime, fixture_mode=fixture_mode)


class CheckServer(ThreadingHTTPServer):
    stopping = False  # set by ask_to_stop
    # Connections waiting to be taken. With the library's 5, some of 30 arriving together waited about a second.
    request_queue_size = 128

    def handle_error(self, request: object, client_address: object) -> None:
        # The default prints the whole traceback, and an error's text can quote a document or a
        # model reply. A caller that hangs up during an error reply is enough to get here.
        error = sys.exc_info()[0]
        print(f"request failed: {error.__name__ if error else 'unknown error'}", file=sys.stderr)

    def __init__(
        self, address: tuple[str, int], readers: CheckReaders, allowed_origins: frozenset[str],
        *, check_timeout: float = CHECK_TIMEOUT_SECONDS, cache: ReadingsCache | None = None,
        limits: Limits = Limits(), briefs: CaseBriefs = CaseBriefs(),
    ) -> None:
        self.readers = readers
        self.allowed_origins = allowed_origins
        self.check_timeout = check_timeout
        self.cache = cache
        self.job_market = job_market_from_env()
        # Without one, code writes every brief: a server never finds a model by itself.
        self.briefs = briefs
        self.limits = limits
        # One address may hold a share of the budget, and always at least one full request. The share
        # is smaller when a proxy header tells visitors apart: without it they may all share one.
        share = limits.upload_bytes // (4 if limits.client_ip_header else 2)
        self.upload_budget = UploadBudget(limits.upload_bytes, max(MAX_BODY_BYTES, share))
        # Parsing a form takes about ten times its size in memory, so one is parsed at a time.
        self.parse_lock = Lock()
        self.check_slots = BoundedSemaphore(limits.concurrent_checks)
        # Job-market lookups are slow too, but must not take the places of document checks.
        self.market_slots = BoundedSemaphore(limits.concurrent_checks)
        self.brief_slots = BoundedSemaphore(limits.concurrent_checks)
        self.pool = ThreadPoolExecutor(max_workers=limits.concurrent_checks, thread_name_prefix="samedeal")
        # Also clears what a killed service left behind.
        self.uploads = UploadFolder()
        super().__init__(address, CheckHandler)

    def ask_to_stop(self, *signal_details: object) -> None:
        # Only noted here: a signal can arrive at any point in the code.
        self.stopping = True

    def service_actions(self) -> None:
        # serve_forever calls this twice a second, between requests, where leaving is safe.
        super().service_actions()
        if self.stopping:
            raise SystemExit(0)

    def count_live_check(self) -> None:
        if self.limits.daily is not None and not self.limits.daily.take():
            raise CheckError("daily_limit_reached", HTTPStatus.TOO_MANY_REQUESTS)

    def run_check(self, parts: dict[str, bytes], gone: Callable[[], bool] | None = None) -> CheckResult:
        if not self.check_slots.acquire(blocking=False):
            raise CheckError("service_busy", HTTPStatus.SERVICE_UNAVAILABLE)
        try:
            pending = self.pool.submit(
                _run_check, parts, self.readers, self.cache, deadline=monotonic() + self.check_timeout,
                before_live=None if self.readers.invented else self.count_live_check, folder=self.uploads,
                gemini=self.limits.gemini, gone=gone,
            )
        except RuntimeError:
            self.check_slots.release()
            raise
        pending.add_done_callback(lambda _: self.check_slots.release())
        return pending.result(timeout=self.check_timeout)

    def run_message_check(self, parts: dict[str, bytes]) -> MessageCheckResult:
        if not self.check_slots.acquire(blocking=False):
            raise CheckError("service_busy", HTTPStatus.SERVICE_UNAVAILABLE)
        try:
            return _run_message_check(
                parts, fixture_mode=os.environ.get("SAMEDEAL_FAKE_SCAM_CHECK") == "1",
                before_live=self.count_live_check,
            )
        finally:
            self.check_slots.release()

    def run_job_market(self, body: bytes, content_type: str) -> dict:
        if not self.market_slots.acquire(blocking=False):
            raise CheckError("service_busy", HTTPStatus.SERVICE_UNAVAILABLE)
        try:
            # A lookup that sends nothing to Kariaa costs nothing, so it is not counted.
            query = parse_request(body, content_type)
            if not self.job_market.invented and query.job_title is not None and query.consent:
                self.count_live_check()
            return self.job_market.lookup(body, content_type)
        finally:
            self.market_slots.release()

    def run_case_brief(self, body: bytes, content_type: str) -> dict:
        raw = read_request(body, content_type)
        held = False

        def take_live() -> bool:
            # With no place or no allowance left, code writes the brief: the helper still gets one.
            nonlocal held
            held = self.brief_slots.acquire(blocking=False)
            return held and (self.limits.briefs is None or self.limits.briefs.take())

        try:
            return self.briefs.brief(raw, take_live=take_live)
        finally:
            if held:
                self.brief_slots.release()

    def server_close(self) -> None:
        super().server_close()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.job_market.close()
        self.uploads.close()


class CheckHandler(BaseHTTPRequestHandler):
    server: CheckServer

    def setup(self) -> None:
        self.request.settimeout(UPLOAD_IDLE_SECONDS)
        super().setup()

    def log_message(self, format: str, *args: object) -> None:
        # Do not log request paths, filenames, body text or upstream errors.
        pass

    def version_string(self) -> str:
        return "samedeal"  # the default names the Python version

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        # The library answers some requests itself, with an HTML page: a method we do not serve,
        # and a request it cannot read. Ours instead. Nothing from the request is repeated.
        if not hasattr(self, "headers"):
            self.headers = Message()  # it gave up before reading them
        self.path = getattr(self, "path", "")
        if self.request_version in ("", "HTTP/0.9"):
            self.request_version = "HTTP/1.0"  # or the status line and headers are left out
        self.close_connection = True
        status, error = {
            HTTPStatus.NOT_IMPLEMENTED: (HTTPStatus.NOT_FOUND, "not_found"),
            HTTPStatus.REQUEST_URI_TOO_LONG: (HTTPStatus.REQUEST_URI_TOO_LONG, "payload_too_large"),
            HTTPStatus.REQUEST_HEADER_FIELDS_TOO_LARGE: (HTTPStatus.REQUEST_HEADER_FIELDS_TOO_LARGE,
                                                        "payload_too_large"),
        }.get(code, (HTTPStatus.BAD_REQUEST, "invalid_request_length"))
        self._drain_small_rejected_post()
        self._fail(status, {"error": error})

    def _reply(self, status: HTTPStatus, payload: object = None, *, preflight: bool = False) -> None:
        body = b"" if payload is None else json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        if body:
            self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Vary", "Origin")
        origin = self.headers.get("Origin")
        if origin in self.server.allowed_origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            if preflight:
                self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def _fail(self, status: HTTPStatus, payload: dict, error: Exception | None = None) -> None:
        # One line per refused or failed request, so a hosted service leaves a trace. Route, status,
        # code and exception class only: never text from a request, a reply or an exception.
        line = f"request failed: route={self.path if self.path in ROUTES else 'other'}"
        line += f" status={int(status)} code={payload['error']}"
        if error is not None:
            line += f" exception={type(error).__name__}"
        sys.stderr.write(line + "\n")  # one write, so two requests cannot share a line
        sys.stderr.flush()
        try:
            self._reply(status, payload)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the caller has gone: the line above already says what happened

    def _drain_small_rejected_post(self) -> None:
        # Closing with unread bytes can reset a Windows connection before the
        # client receives the rejection. Discard only a small, bounded body.
        lengths = self.headers.get_all("Content-Length", [])
        if (
            self.command not in ("POST", "PUT", "PATCH", "DELETE") or self.headers.get("Transfer-Encoding")
            or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0])
        ):
            return
        remaining = int(lengths[0])
        if remaining > REJECT_DRAIN_BYTES:
            return
        deadline = monotonic() + REJECT_DRAIN_SECONDS
        original_timeout = self.connection.gettimeout()
        try:
            while remaining:
                budget = deadline - monotonic()
                if budget <= 0:
                    break
                self.connection.settimeout(budget)
                chunk = self.rfile.read1(min(remaining, 4096))
                if not chunk:
                    break
                remaining -= len(chunk)
        except OSError:
            pass
        finally:
            self.connection.settimeout(original_timeout)

    def _route(self, *, preflight: bool = False) -> bool:
        origins = self.headers.get_all("Origin", [])
        if (preflight and not origins) or (
            origins and (len(origins) != 1 or origins[0] not in self.server.allowed_origins)
        ):
            self._drain_small_rejected_post()
            self._fail(HTTPStatus.FORBIDDEN, {"error": "origin_refused"})
        elif self.path not in ROUTES:
            self._fail(HTTPStatus.NOT_FOUND, {"error": "not_found"})
        else:
            return True
        return False

    def do_OPTIONS(self) -> None:
        if self._route(preflight=True):
            method = self.headers.get("Access-Control-Request-Method", "")
            requested = self.headers.get("Access-Control-Request-Headers", "")
            if method != "POST" or any(
                header.strip().lower() != "content-type" for header in requested.split(",") if header.strip()
            ):
                self._fail(HTTPStatus.FORBIDDEN, {"error": "cors_preflight_refused"})
                return
            self._reply(HTTPStatus.NO_CONTENT, preflight=True)

    def do_GET(self) -> None:
        # For the host's health check: it reads no document and calls no model.
        if self.path == HEALTH_PATH:
            self._reply(HTTPStatus.OK, {"status": "ok"})
        else:
            self._reply(HTTPStatus.NOT_FOUND, {"error": "not_found"})

    def do_HEAD(self) -> None:
        # Uptime monitors often ask with HEAD: GET's answer, and _reply leaves the body out.
        self.do_GET()

    def _visitor_key(self) -> str:
        header = self.server.limits.client_ip_header
        values = self.headers.get_all(header, []) if header else []
        return visitor_key(self.client_address[0], values)

    def _visitor_left(self) -> bool:
        """True once the caller has closed the connection. Asked from the thread doing the check."""
        try:
            with selectors.DefaultSelector() as waiting:
                waiting.register(self.connection, selectors.EVENT_READ)
                return bool(waiting.select(0)) and self.connection.recv(1, socket.MSG_PEEK) == b""
        except ConnectionError:
            return True
        except (OSError, ValueError):
            return False  # when in doubt, the check goes on

    def _check_visitor(self, key: str) -> None:
        visitors = self.server.limits.visitors
        if visitors is not None and not visitors.allow(key):
            raise CheckError("rate_limited", HTTPStatus.TOO_MANY_REQUESTS)

    def _read_body(self, size: int, key: str, refusal: CheckError | None) -> bytes:
        """Read the upload. On success its size stays counted in the upload budget.

        A refused upload is still read, and thrown away, so the browser receives the code
        instead of a reset.
        """
        budget = self.server.upload_budget
        started = monotonic()
        body = bytearray()
        received = 0
        kept = False
        window_started, window_received = started, 0
        try:
            while received < size:
                allowed = min(UPLOAD_MAX_SECONDS, UPLOAD_GRACE_SECONDS + received / UPLOAD_MIN_BYTES_PER_SECOND)
                left = allowed - (monotonic() - started)
                if left <= 0:
                    raise TimeoutError
                self.connection.settimeout(min(UPLOAD_IDLE_SECONDS, left))
                chunk = self.rfile.read1(min(size - received, 65536))
                if not chunk:
                    break
                received += len(chunk)
                now = monotonic()
                if now - window_started >= UPLOAD_STALL_WINDOW_SECONDS and received < size:
                    needed = UPLOAD_STALL_BYTES_PER_SECOND * (now - window_started)
                    if now - started > UPLOAD_GRACE_SECONDS and received - window_received < needed:
                        raise TimeoutError
                    window_started, window_received = now, received
                if refusal is None:
                    if budget.take(key, len(chunk)):
                        body += chunk
                    else:
                        refusal = CheckError("service_busy", HTTPStatus.SERVICE_UNAVAILABLE)
                        budget.give(key, len(body))
                        body = bytearray()
            if received != size:
                raise CheckError("invalid_request_length", HTTPStatus.BAD_REQUEST)
            if refusal is not None:
                raise refusal
            kept = True
            return bytes(body)
        finally:
            if not kept:
                budget.give(key, len(body))
            self.connection.settimeout(UPLOAD_IDLE_SECONDS)

    def do_POST(self) -> None:
        if not self._route():
            return
        key = self._visitor_key()
        held = 0  # bytes of this upload counted in the budget until the request ends
        try:
            length = self.headers.get_all("Content-Length", [])
            if self.headers.get("Transfer-Encoding") or len(length) != 1 or not re.fullmatch(r"[0-9]{1,12}", length[0]):
                raise CheckError("invalid_request_length", HTTPStatus.BAD_REQUEST)
            size = int(length[0])
            json_limits = {JOB_MARKET_PATH: MAX_REQUEST_BYTES, CASE_BRIEF_PATH: MAX_BRIEF_BYTES}
            if size > json_limits.get(self.path, MAX_BODY_BYTES):
                raise CheckError("payload_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            if size == 0:
                raise CheckError("empty_request", HTTPStatus.BAD_REQUEST)
            # Decided before the body arrives, so a refused visitor's upload is never held.
            refusal = None
            try:
                self._check_visitor(key)
            except CheckError as exc:
                refusal = exc
            body = self._read_body(size, key, refusal)
            held = size
            if self.path == JOB_MARKET_PATH:
                self._reply(HTTPStatus.OK, self.server.run_job_market(body, self.headers.get("Content-Type", "")))
                return
            if self.path == CASE_BRIEF_PATH:
                self._reply(HTTPStatus.OK, self.server.run_case_brief(body, self.headers.get("Content-Type", "")))
                return
            fields = MESSAGE_CHECK_FIELDS if self.path == MESSAGE_CHECK_PATH else FIELDS
            with self.server.parse_lock:
                form = _parse_form(self.headers.get("Content-Type", ""), body, fields=fields)
            del body  # the form holds its own copy of the files
            if self.path == MESSAGE_CHECK_PATH:
                result = self.server.run_message_check(form)
            else:
                result = self.server.run_check(form, gone=self._visitor_left)
            self._reply(HTTPStatus.OK, result)
        except CheckError as exc:
            self._fail(exc.status, {"error": exc.code, **exc.details})
        except (JobMarketInputError, CaseBriefError) as exc:
            self._fail(exc.status, {"error": exc.code})
        except (BrokenPipeError, ConnectionResetError, VisitorGone):
            return
        except ReaderUnavailable as exc:
            self._fail(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "reader_not_connected"}, exc)
        except (TimeoutError, URLError) as exc:
            timeout = isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError)
            status = HTTPStatus.GATEWAY_TIMEOUT if timeout else HTTPStatus.BAD_GATEWAY
            self._fail(status, {"error": "timeout" if timeout else "reader_failed"}, exc)
        except RuntimeError as exc:
            if str(exc).startswith("Missing backend API key for "):
                self._fail(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "reader_not_connected"}, exc)
            else:
                self._fail(HTTPStatus.BAD_GATEWAY, {"error": "reader_failed"}, exc)
        except Exception as exc:
            self._fail(HTTPStatus.BAD_GATEWAY, {"error": "reader_failed"}, exc)
        finally:
            self.server.upload_budget.give(key, held)


def _allowed_origins(value: str) -> frozenset[str]:
    origins = frozenset(part.strip() for part in value.split(",") if part.strip())
    for origin in origins:
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None
            or parsed.path or parsed.query or parsed.fragment or any(char.isspace() for char in origin)
            or "*" in origin  # no browser sends one, so a wildcard would never match
        ):
            raise ValueError("SAMEDEAL_ALLOWED_ORIGINS must contain exact HTTP or HTTPS origins")
        parsed.port
    return origins


def _address(environ: Mapping[str, str]) -> tuple[str, int]:
    # Loopback unless a host is named, so a local run is never open to the network.
    host = environ.get("HOST", "").strip() or "127.0.0.1"
    port = environ.get("PORT", "").strip() or environ.get("SAMEDEAL_CHECK_PORT", "").strip() or "8766"
    return host, int(port)


def _key_set(name: str) -> str:
    try:
        get_backend_api_key(name)
    except RuntimeError:
        return "no"
    return "yes"


def _startup_line(
    address: tuple[str, int], origins: frozenset[str], environ: Mapping[str, str], limits: Limits,
) -> str:
    """What this service was started with. Keys are only said to be set or not."""
    def mode(*switches: str) -> str:
        return "fixture" if any(environ.get(switch) == "1" for switch in switches) else "live"

    fields = {
        "checks": mode("SAMEDEAL_FAKE_READERS"),
        "message_check": mode("SAMEDEAL_FAKE_SCAM_CHECK"),
        "job_market": mode("SAMEDEAL_FAKE_JOB_MARKET", "SAMEDEAL_FAKE_READERS"),
        "agent": "on" if agent_config.enabled() else "off",
        "origins": ",".join(sorted(origins)) or "none",
        "client_ip_header": limits.client_ip_header or "not set",
        "visitor_limit": limits.visitors.limit if limits.visitors else "none",
        "max_checks": limits.concurrent_checks,
        "upload_mb": limits.upload_bytes // (1024 * 1024),
        "daily_live_limit": limits.daily.limit if limits.daily else "none",
        "daily_brief_limit": limits.briefs.limit if limits.briefs else "none",
        "gemini_key": _key_set("GEMINI_API_KEY"),
        "adaption_key": _key_set("ADAPTION_API_KEY"),
        "kariaa_key": _key_set("KARIAA_API_KEY"),
    }
    host, port = address
    return f"check service on {host}:{port}: " + " ".join(f"{name}={value}" for name, value in fields.items())


def main() -> None:
    from reader.preprocess import model_image_setting

    model_image_setting()  # a mistyped setting stops the start, not every check
    origins = _allowed_origins(os.environ.get("SAMEDEAL_ALLOWED_ORIGINS", DEFAULT_ORIGIN))
    fake = os.environ.get("SAMEDEAL_FAKE_READERS") == "1"
    enable_cache = os.environ.get("SAMEDEAL_CACHE_READINGS") == "1" and not fake
    readers = configured_readers(fake=fake, cache=enable_cache, agent=agent_config.enabled())
    cache = None
    if readers.model_key is not None:
        cache = ReadingsCache(CACHE_DIRECTORY / "readings.sqlite3", readers.model_key, demo_inputs())
    limits = limits_from_env(os.environ)
    with CheckServer(
        _address(os.environ), readers, origins, cache=cache, limits=limits,
        briefs=briefs_from_env(os.environ),
    ) as server:
        # A host stops a container with SIGTERM, which process 1 ignores unless it handles it.
        signal.signal(signal.SIGTERM, server.ask_to_stop)
        print(_startup_line(server.server_address[:2], origins, os.environ, limits), flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
