"""Server-side reader wiring and explicitly invented fixture replay."""

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

from api.formats import FACT_NAMES, DocumentLanguage, DocumentReading, Fact, FactValue

if TYPE_CHECKING:
    from agent.hook import AgentHook

REPO = Path(__file__).resolve().parents[1]
TESTSET = REPO / "testset"
MODEL_TIMEOUT_SECONDS = 35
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


def _live_promise(text: str | None = None, path: Path | None = None) -> DocumentReading:
    try:
        from reader.promise import read_promise
    except ModuleNotFoundError as exc:
        if exc.name != "reader.promise":
            raise
        raise ReaderUnavailable from exc
    from agent.capture import recording

    direct, translated = recording(_live_adapters())
    return cast(DocumentReading, read_promise(
        text=text,
        path=path,
        adapter_a=direct,
        adapter_b=translated,
        include_recruiter_facts=LIVE_INCLUDE_RECRUITER_FACTS,
    ).to_dict())


def _live_adapters():
    from reader.adapters import AnthropicVisionAdapter, GeminiVisionAdapter

    return GeminiVisionAdapter(timeout_s=MODEL_TIMEOUT_SECONDS), AnthropicVisionAdapter(
        timeout_s=MODEL_TIMEOUT_SECONDS,
    )


def _live_model_key(
    *,
    repo: Path = REPO,
    include_recruiter_facts: bool | None = None,
    timeout_seconds: int | None = None,
) -> str:
    direct, translated = _live_adapters()
    versions = hashlib.sha256()
    config = {
        "direct": f"{direct.family}:{direct.model_id}",
        "translated": f"{translated.family}:{translated.model_id}",
        "include_recruiter_facts": (
            LIVE_INCLUDE_RECRUITER_FACTS if include_recruiter_facts is None else include_recruiter_facts
        ),
        "model_timeout_seconds": MODEL_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds,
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
    return f"{direct.family}:{direct.model_id},{translated.family}:{translated.model_id}:{versions.hexdigest()}"


def _live_contract(path: Path) -> DocumentReading:
    from agent.capture import recording
    from reader.pipeline import DocumentReaderPipeline

    pipeline = DocumentReaderPipeline(
        *recording(_live_adapters()), include_recruiter_facts=LIVE_INCLUDE_RECRUITER_FACTS,
    )
    return cast(DocumentReading, pipeline.read(path).to_dict())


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
