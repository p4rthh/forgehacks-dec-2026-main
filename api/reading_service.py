"""Server-side reader wiring and explicitly invented fixture replay."""

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import asdict, dataclass
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
from ssl import SSLCertVerificationError, SSLError
import sys
from threading import Event, Thread
from time import monotonic, sleep
from typing import TYPE_CHECKING, Any, Protocol, cast
from urllib.error import HTTPError, URLError

from agent.config import company_of
from api.formats import FACT_NAMES, DocumentLanguage, DocumentReading, Fact, FactValue

if TYPE_CHECKING:
    from agent.hook import AgentHook
    from api.limits import Places

REPO = Path(__file__).resolve().parents[1]
TESTSET = REPO / "testset"
MODEL_TIMEOUT_SECONDS = 45
BACKUP_MODEL_TIMEOUT_SECONDS = 35


@dataclass(frozen=True)
class LiveModel:
    provider: str
    model_id: str
    reasoning_effort: str | None = None

    @property
    def name(self) -> str:
        return f"{self.provider}:{self.model_id}"


# The one place the live readers are named. A pair is (reading A, straight from the
# document; reading B, through English), and its two models come from different companies.
PRIMARY_READERS = (
    LiveModel("gemini", "gemini-3.5-flash-lite"),
    LiveModel("adaption", "deepseek-v4.1-flash-1017", reasoning_effort="none"),
)
# Can read a document when Gemini is down. Chosen on the saved hard-set readings (README).
BACKUP_READERS = (
    LiveModel("adaption", "deepseek-v4.1-flash-1017", reasoning_effort="none"),
    LiveModel("adaption", "glm-5.3-flash", reasoning_effort="none"),
)
# "1" turns the backup pair on. It is off by default: it misses the 2% bar for silent errors.
BACKUP_ENV = "SAMEDEAL_BACKUP_READERS"
GEMINI_DOWN_STATUSES = frozenset({429, 500, 502, 503, 504})
# A call that fails this way, or loses its connection, is tried again, for either provider.
RETRY_STATUSES = frozenset({500, 502, 503, 504})
RETRY_PAUSES_SECONDS = (1.0, 3.0)
# An overloaded model (503) that said so quickly gets one more, later try.
LATE_503_PAUSE_SECONDS = 10.0
FAST_503_SECONDS = 10.0
# The reader code checks companies by "family"; the reading names the provider again.
_NAMES_BY_FAMILY = {
    f"{company_of(model.model_id)}:{model.model_id}": model.name
    for model in (*PRIMARY_READERS, *BACKUP_READERS)
}
# The smoke run sets this to see every call: (model, seconds, outcome, token usage).
model_call_observer: Callable[[str, float, str, dict | None], None] | None = None
MODEL_CALL_THREAD = "samedeal-model-call"
# When the running check expires (monotonic seconds); the server sets it around each read.
check_deadline: ContextVar[float | None] = ContextVar("samedeal_check_deadline", default=None)
# The running check's share of Gemini's requests a minute; the server sets it as it does the deadline.
gemini_places: "ContextVar[Places | None]" = ContextVar("samedeal_gemini_places", default=None)
LIVE_INCLUDE_RECRUITER_FACTS = True
_READER_CACHE_FILES = (
    "reader/adapters.py",
    "reader/arabic.py",
    "reader/env.py",
    "reader/pipeline.py",
    "reader/preprocess.py",
    "reader/promise.py",
    "reader/prompts.py",
    "reader/schema.py",
    "reader/support.py",
    "reader/verifier.py",
    "api/reading_service.py",
)


class ReaderUnavailable(RuntimeError):
    """A required reader integration or its server configuration is absent."""


class PromiseReader(Protocol):
    def __call__(
        self, text: str | None = None, path: Path | None = None,
    ) -> DocumentReading: ...


@dataclass(frozen=True)
class CheckReaders:
    promise: PromiseReader
    contract: Callable[[Path], DocumentReading]
    invented: bool = False
    model_key: str | None = None
    agent: "AgentHook | None" = None


class GeminiUnavailable(Exception):
    """Gemini could not be reached, was too slow or turned the call away."""


def _gemini_is_down(error: BaseException) -> bool:
    if isinstance(error, HTTPError):
        return error.code in GEMINI_DOWN_STATUSES
    return isinstance(error, (URLError, TimeoutError, HTTPException, SSLError))


def _worth_retrying(error: BaseException | None) -> bool:
    """A server fault or a broken connection. Never a rate limit, a timeout or a bad reply."""
    if isinstance(error, HTTPError):
        return error.code in RETRY_STATUSES
    # A certificate that fails the check will fail it again.
    cause = error.reason if isinstance(error, URLError) else error
    if isinstance(cause, (TimeoutError, SSLCertVerificationError)):
        return False
    return isinstance(error, (URLError, ConnectionError, HTTPException, SSLError))


class _ModelCall:
    """One model call on its own thread, with model_timeout_seconds() from start to finish.

    Retries, at most two, or three after a quick 503, share that time. No call outlives the check that asked for it:
    it gets only the time the check has left, and none starts once that is gone.

    The adapters' own timeout limits each wait on the socket, not the whole call.
    """

    def __init__(self, model: LiveModel, adapter: Any, request: dict[str, Any]) -> None:
        self.model = model
        self._done = Event()
        self._result: Any = None
        self._error: BaseException | None = None
        self._deadline = monotonic() + model_timeout_seconds()
        check_ends = check_deadline.get()
        if check_ends is not None:
            left = check_ends - monotonic()
            if left <= 0:
                self._retry_before, self._error = 0.0, TimeoutError()
                self._done.set()
                return
            self._deadline = min(self._deadline, check_ends)
            # The adapter's own limit ends the request itself, not only our wait for it.
            if isinstance(getattr(adapter, "timeout_s", None), (int, float)):
                adapter.timeout_s = min(adapter.timeout_s, left)
        # No retry starts once this call's time is up.
        self._retry_before = self._deadline
        self._places = gemini_places.get() if model.provider == "gemini" else None
        Thread(target=self._run, args=(adapter, request), name=MODEL_CALL_THREAD, daemon=True).start()

    def give_up(self) -> None:
        """Nobody will use this call's answer, so it is not to be retried."""
        self._retry_before = 0.0

    def _run(self, adapter: Any, request: dict[str, Any]) -> None:
        try:
            if self._places is not None:
                self._places.take()
            took = self._attempt(adapter, request)
            for number, pause in enumerate((*RETRY_PAUSES_SECONDS, LATE_503_PAUSE_SECONDS)):
                if number == len(RETRY_PAUSES_SECONDS) and not (
                    isinstance(self._error, HTTPError) and self._error.code == 503 and took <= FAST_503_SECONDS
                ):
                    break
                if not _worth_retrying(self._error) or monotonic() + pause >= self._retry_before:
                    break
                sleep(pause)
                if monotonic() >= self._retry_before:  # the pause may have overrun, or nobody is waiting
                    break
                if self._places is not None and not self._places.take(retry=True):
                    break  # one more request this minute would only be turned away
                took = self._attempt(adapter, request)
        finally:
            self._done.set()

    def _attempt(self, adapter: Any, request: dict[str, Any]) -> float:
        """Make one request and return how long it took."""
        started = monotonic()
        try:
            self._result, self._error = adapter.read_document(**request), None
        except BaseException as error:  # handed to the thread that asked for the result
            self._error = error
        observer = model_call_observer
        if observer is not None:
            meta = getattr(adapter, "last_call_meta", None) or {}
            outcome = "ok" if self._error is None else type(self._error).__name__
            if isinstance(self._error, HTTPError):
                outcome = f"HTTPError {self._error.code}"  # never the body: it can quote input
            observer(self.model.name, monotonic() - started, outcome, meta.get("usage"))
        return monotonic() - started

    def result(self) -> Any:
        try:
            if not self._done.wait(max(0.0, self._deadline - monotonic())):
                raise TimeoutError
            # The server takes a bare connection error to be its own caller hanging up,
            # and sends no reply at all.
            if isinstance(self._error, ConnectionError):
                raise URLError(self._error) from self._error
            if self._error is not None:
                raise self._error
        except Exception as error:
            if self.model.provider == "gemini" and _gemini_is_down(error):
                raise GeminiUnavailable(type(error).__name__) from error
            raise
        return self._result


class _SecondReading:
    """Reading B, as the reader pipeline sees it. Its call starts with reading A's."""

    def __init__(self, model: LiveModel, adapter: Any) -> None:
        self.model, self.adapter = model, adapter
        self.family, self.model_id = company_of(model.model_id), model.model_id
        self.pending: _ModelCall | None = None

    def read_document(self, **_request: Any) -> Any:
        call, self.pending = self.pending, None
        assert call is not None, "reading A must be asked first"
        return call.result()


class _FirstReading:
    """Reading A. It starts both calls, so the two run at the same time."""

    def __init__(self, model: LiveModel, adapter: Any, second: _SecondReading) -> None:
        self.model, self.adapter, self.second = model, adapter, second
        self.family, self.model_id = company_of(model.model_id), model.model_id

    def read_document(self, **request: Any) -> Any:
        second = self.second
        second.pending = _ModelCall(second.model, second.adapter, {**request, "mode": "via_english"})
        try:
            return _ModelCall(self.model, self.adapter, request).result()
        except BaseException:
            second.pending.give_up()
            raise


def _live_promise(text: str | None = None, path: Path | None = None) -> DocumentReading:
    try:
        from reader.promise import read_promise
    except ModuleNotFoundError as exc:
        if exc.name != "reader.promise":
            raise
        raise ReaderUnavailable from exc
    return _read_with_backup(lambda direct, translated: read_promise(
        text=text,
        path=path,
        adapter_a=direct,
        adapter_b=translated,
        include_recruiter_facts=LIVE_INCLUDE_RECRUITER_FACTS,
    ).to_dict())


def _adapter(model: LiveModel):
    from reader.adapters import GeminiVisionAdapter, OpenAICompatibleVisionAdapter

    timeout = model_timeout_seconds()
    if model.provider == "gemini":
        return GeminiVisionAdapter(model_id=model.model_id, timeout_s=timeout)
    if model.provider == "adaption":
        return OpenAICompatibleVisionAdapter(
            model_id=model.model_id, timeout_s=timeout,
            reasoning_effort=model.reasoning_effort,
        )
    raise ValueError(f"No reader for provider {model.provider!r}")


def _pair(models: tuple[LiveModel, LiveModel]):
    first, second = models
    companies = {company_of(first.model_id), company_of(second.model_id)}
    if None in companies or len(companies) != 2:
        raise ValueError("The two readings must come from different companies")
    reading_b = _SecondReading(second, _adapter(second))
    return _FirstReading(first, _adapter(first), reading_b), reading_b


def _live_adapters():
    return _pair(PRIMARY_READERS)


def _backup_adapters():
    return _pair(BACKUP_READERS)


def _named(reading: dict[str, Any]) -> DocumentReading:
    for slot in ("model_a", "model_b"):
        reading[slot] = _NAMES_BY_FAMILY.get(reading[slot], reading[slot])
    return cast(DocumentReading, reading)


def backup_enabled() -> bool:
    return os.environ.get(BACKUP_ENV) == "1"


def model_timeout_seconds() -> int:
    """Per-call limit: 45 s with the backup off, 35 s with it on so four steps fit 145 s."""
    return BACKUP_MODEL_TIMEOUT_SECONDS if backup_enabled() else MODEL_TIMEOUT_SECONDS


def _read_with_backup(read: Callable[[Any, Any], dict[str, Any]]) -> DocumentReading:
    """Read one document with the primary pair, or, if turned on, the backup pair when Gemini is down.

    Any other failure is raised: a call that failed is never a reading.
    """
    from agent.capture import recording

    try:
        return _named(read(*recording(_live_adapters())))
    except GeminiUnavailable as error:
        if not backup_enabled():
            raise error.__cause__  # Gemini's own error: reader_failed or timeout
        deadline = check_deadline.get()
        if deadline is not None and monotonic() >= deadline:
            raise TimeoutError from error  # the reply is already sent: spend nothing more
        print(f"Gemini unavailable ({error}); using the backup readers", file=sys.stderr)
    return _named(read(*recording(_backup_adapters())))


def _live_model_key(
    *,
    repo: Path = REPO,
    include_recruiter_facts: bool | None = None,
    timeout_seconds: int | None = None,
) -> str:
    direct, translated = PRIMARY_READERS
    versions = hashlib.sha256()
    config = {
        "readers": [asdict(model) for model in (*PRIMARY_READERS, *BACKUP_READERS)],
        "backup_readers": backup_enabled(),
        "include_recruiter_facts": (
            LIVE_INCLUDE_RECRUITER_FACTS if include_recruiter_facts is None else include_recruiter_facts
        ),
        "model_timeout_seconds": model_timeout_seconds() if timeout_seconds is None else timeout_seconds,
        "model_image": os.environ.get("SAMEDEAL_MODEL_IMAGE", "").strip().lower() or "png",
    }
    versions.update(json.dumps(config, sort_keys=True).encode("utf-8"))
    versions.update(b"\0")
    for relpath in _READER_CACHE_FILES:
        data = (repo / relpath).read_bytes()
        versions.update(relpath.encode("utf-8"))
        versions.update(b"\0")
        versions.update(str(len(data)).encode("ascii"))
        versions.update(b"\0")
        versions.update(data)
        versions.update(b"\0")
    return f"{direct.name},{translated.name}:{versions.hexdigest()}"


def _live_contract(path: Path) -> DocumentReading:
    from reader.pipeline import DocumentReaderPipeline

    return _read_with_backup(lambda direct, translated: DocumentReaderPipeline(
        direct, translated, include_recruiter_facts=LIVE_INCLUDE_RECRUITER_FACTS,
    ).read(path).to_dict())


def _fixture_reading(facts: list[Fact], language: DocumentLanguage) -> DocumentReading:
    return {
        "language_hint": language, "page_count": 1,
        "model_a": "fixture:direct", "model_b": "fixture:translated",
        "quality": {"needs_retake": False, "page_count": 1, "issues": []},
        "facts": facts, "notes": [],
    }


def _fixture_pair(
    case_dir: Path, language: DocumentLanguage, *, promise: bool = False,
) -> DocumentReading:
    from reader.adapters import parse_model_json_response
    from reader.verifier import verify_dual_readings

    record = json.loads((case_dir / "model_readings.json").read_text(encoding="utf-8"))
    if record.get("invented") is not True or record.get("fixture_only") is not True:
        raise ReaderUnavailable
    direct, translated = (
        parse_model_json_response(json.dumps({"facts": record[slot]}))
        for slot in ("reading_a", "reading_b")
    )
    if promise:
        facts = verify_dual_readings(direct, translated, promise_mode=True)
    else:
        facts = verify_dual_readings(direct, translated)
    return _fixture_reading([cast(Fact, fact.to_dict()) for fact in facts], language)


def _invented_promise(text: str | None = None, path: Path | None = None) -> DocumentReading:
    promise_case = TESTSET / "promises" / "promise_001"
    if (promise_case / "model_readings.json").is_file():
        return _fixture_pair(promise_case, "en", promise=True)

    # The initial contract fixture also provides the paired invented promise terms.
    record = json.loads((TESTSET / "cases/case_001/ground_truth.json").read_text(encoding="utf-8"))
    if record.get("invented") is not True:
        raise ReaderUnavailable
    facts: list[Fact] = []
    for name in FACT_NAMES:
        term = record["promise"][name]
        status = term["status"]
        value: FactValue = term["value"] if status == "read" else None
        unit = term["unit"] if status == "read" else None
        words = " ".join(str(part) for part in (name.replace("_", " "), value, unit) if part is not None)
        facts.append({
            "fact": name, "status": status, "value": value, "unit": unit,
            "source_text": words if status == "read" else None,
            "page": 1 if status == "read" else None,
            "reading_a": value, "reading_b": value,
        })
    return _fixture_reading(facts, "en")


def configured_readers(*, fake: bool, cache: bool = False, agent: bool = False) -> CheckReaders:
    hook = None
    if agent:
        from agent.hook import demo_hook, live_hook

        hook = demo_hook() if fake else live_hook()
    if fake:
        return CheckReaders(
            _invented_promise,
            lambda _path: _fixture_pair(TESTSET / "cases/case_001", "ar"),
            invented=True,
            agent=hook,
        )
    return CheckReaders(
        _live_promise, _live_contract, model_key=_live_model_key() if cache else None,
        agent=hook,
    )
