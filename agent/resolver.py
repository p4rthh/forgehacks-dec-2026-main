"""The loop: a model picks each next step, code in agent/rules.py decides.

Only facts left as cannot_verify are touched. Every failure, timeout or limit
leaves the fact exactly as the normal two readings left it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
from queue import Empty, Queue
from threading import Lock, Semaphore, Thread
from time import monotonic
from typing import Any, Callable, TypeVar

from agent import config, prompts
from agent.models import Model, ModelUnavailable, Usage, build_model
from agent.pages import READ_PDF_DPI, ZOOM_PDF_DPI, bands, full_page, render_pages
from agent.rules import Checks, Observation, decide
from reader.schema import FACT_NAMES, Fact, RawFactExtraction, ReadMode

SLOT_MODES: dict[str, ReadMode] = {"first": "direct_original", "second": "via_english", "third": "direct_original"}
# Settled first when the document's step limit is shared out.
PRIORITY = (
    "basic_pay", "total_pay", "allowances", "daily_hours", "days_off",
    "recruitment_fees_paid_by", "passport_kept_by_employer", "deductions_permitted",
    "contract_length_months", "probation_days", "job_title",
)
FINISHING = ("ask_for_new_photo", "stay_cannot_verify")
MAX_QUOTE_CHARS = 300

Answer = TypeVar("Answer")


@dataclass
class AgentDocument:
    """One uploaded document after the normal two readings."""

    kind: str  # "promise" or "contract"
    reading: dict[str, Any]
    raw: dict[str, dict[str, RawFactExtraction]]  # read mode -> fact -> what the model said
    contents: bytes | None = None
    extension: str | None = None
    text: str | None = None  # cleaned pasted promise, when there is no file


def eligible(document: AgentDocument) -> list[str]:
    """Facts both readings left as cannot_verify, in a document that passed the photo check."""
    quality = document.reading.get("quality")
    if not isinstance(quality, dict) or quality.get("needs_retake"):
        return []
    # Without what each model actually said, "found nothing" cannot be told from "unsure".
    if not all(mode in document.raw for mode in ("direct_original", "via_english")):
        return []
    disputed = {fact["fact"] for fact in document.reading["facts"] if fact["status"] == "cannot_verify"}
    return [name for name in PRIORITY if name in disputed and name in FACT_NAMES]


def parse_answer(answer: str, fact: str) -> RawFactExtraction | None:
    """Read one fact from a model's JSON. A missing or malformed fact is no reading."""
    start = answer.find("{")
    if start == -1:
        return None
    try:
        data, _ = json.JSONDecoder().raw_decode(answer, idx=start)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    facts = data.get("facts", data)
    if isinstance(facts, list):
        matches = [item for item in facts if isinstance(item, dict) and item.get("fact") == fact]
        entry = matches[0] if len(matches) == 1 else None
    else:
        entry = facts.get(fact) if isinstance(facts, dict) else None
    if not isinstance(entry, dict) or entry.get("status") not in ("read", "not_stated", "cannot_verify"):
        return None
    value, unit, quote, page = (entry.get(key) for key in ("value", "unit", "source_text", "page"))
    if not isinstance(value, (int, float, str, bool, type(None))):
        return None
    if not isinstance(unit, (str, type(None))) or not isinstance(quote, (str, type(None))):
        return None
    return RawFactExtraction(
        fact=fact, status=entry["status"], value=value, unit=unit, source_text=quote,
        page=page if isinstance(page, int) and not isinstance(page, bool) else None,
        from_header=bool(entry.get("from_header", False)),
        conditional_only=bool(entry.get("conditional_only", False)),
    )


class _Stopped(Exception):
    """The time budget is spent."""


class _Run:
    """Time limit and results shared by every fact of one check."""

    def __init__(self, budget: float) -> None:
        self.end = monotonic() + budget
        self.lock = Lock()
        self.closed = False
        self.accepted: dict[tuple[str, str], Fact] = {}
        self.rate_limited: set[str] = set()
        self._calls = Semaphore(config.PARALLEL_CALLS)

    def call(self, model: Model, request: Callable[[float], Answer]) -> Answer:
        """Make one paced model call. A rate limited provider is not asked again."""
        if not self._calls.acquire(timeout=self.timeout()):
            raise _Stopped
        try:
            if model.provider in self.rate_limited:
                raise ModelUnavailable("rate limited", rate_limited=True)
            return request(self.timeout())
        except ModelUnavailable as exc:
            if exc.rate_limited:
                self.rate_limited.add(model.provider)
            raise
        finally:
            self._calls.release()

    def timeout(self) -> float:
        left = self.end - monotonic()
        if self.closed or left < config.MIN_CALL_SECONDS:
            raise _Stopped
        return min(config.CALL_TIMEOUT_SECONDS, left)


class _Once:
    """An answer asked for once and shared by every fact of a document."""

    def __init__(self) -> None:
        self.lock = Lock()
        self.asked = False
        self.answer: Any = None

    def get(self, ask: Callable[[], Any]) -> Any:
        with self.lock:
            if not self.asked:
                try:
                    self.answer = ask()
                except ModelUnavailable:
                    self.answer = None
                self.asked = True
            return self.answer


class _Document:
    def __init__(self, source: AgentDocument, disputed: list[str], agent: "Agent", run: _Run) -> None:
        self.source = source
        self.disputed = disputed
        self.agent = agent
        self.run = run
        self.promise = source.kind == "promise"
        self.language = str(source.reading.get("language_hint") or ("en" if self.promise else "ar"))
        self.page_count = int(source.reading.get("page_count") or 1)
        self.has_images = source.contents is not None
        self.checks = Checks(
            promise_mode=self.promise, corpus=None if self.has_images else source.text,
            page_count=self.page_count,
        )
        self.steps = 0
        self.lock = Lock()
        self._images_lock = Lock()
        self._images: dict[int, list[Any]] = {}
        self._third = _Once()
        self._rereads = {slot: _Once() for slot in SLOT_MODES}

        self.slots: dict[str, tuple[str | None, Model | None]] = {}
        for slot, key in (("first", "model_a"), ("second", "model_b")):
            provider, _, model_id = str(source.reading.get(key) or "").partition(":")
            self.slots[slot] = (config.company_of(model_id), agent.build(provider, model_id))
        companies = {company for company, _ in self.slots.values()}
        self.slots["third"] = (None, None)
        if None not in companies:
            for provider, model_id in agent.third_models:
                company = config.company_of(model_id)
                if company is not None and company not in companies:
                    self.slots["third"] = (company, agent.build(provider, model_id))
                    break

    def take_step(self) -> bool:
        with self.lock:
            if self.steps >= config.MAX_STEPS_PER_DOCUMENT:
                return False
            self.steps += 1
            return True

    def images(self, dpi: int) -> list[Any]:
        with self._images_lock:
            if dpi not in self._images:
                assert self.source.contents is not None and self.source.extension is not None
                self._images[dpi] = render_pages(self.source.contents, self.source.extension, dpi=dpi)
            return self._images[dpi]

    def third_reading(self) -> str | None:
        """The third model's reading of the whole document."""
        model = self.slots["third"][1]
        assert model is not None

        def ask() -> str:
            pages = [full_page(image) for image in self.images(READ_PDF_DPI)] if self.has_images else []
            prompt = prompts.reading_prompt(SLOT_MODES["third"], self.language, promise=self.promise)
            text = None if self.has_images else self.source.text
            return self.run.call(
                model, lambda timeout: model.complete_json(prompt, images=pages, text=text, timeout=timeout),
            )

        return self._third.get(ask)

    def reread(self, slot: str) -> list[tuple[int, str]] | None:
        """One model's answers about the disputed facts, from larger sections of every page.

        Returns None, meaning no reading at all, if any page could not be read:
        the missing page might be the one that says otherwise.
        """
        model = self.slots[slot][1]
        assert model is not None

        def ask() -> list[tuple[int, str]] | None:
            pages = self.images(ZOOM_PDF_DPI)
            prompt = prompts.reread_prompt(
                self.disputed, SLOT_MODES[slot], self.language, promise=self.promise,
            )
            answers: list[str | None] = [None] * len(pages)

            def read_page(index: int) -> None:
                try:
                    images = bands(pages[index])
                    answers[index] = self.run.call(
                        model,
                        lambda timeout: model.complete_json(prompt, images=images, text=None, timeout=timeout),
                    )
                except Exception:
                    pass

            threads = [Thread(target=read_page, args=(index,), daemon=True) for index in range(len(pages))]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=max(0.0, self.run.end - monotonic()))
            if any(answer is None for answer in answers):
                return None
            return [(index + 1, answer) for index, answer in enumerate(answers) if answer is not None]

        return self._rereads[slot].get(ask)


def _quote(raw: RawFactExtraction | None) -> str | None:
    text = (raw.source_text or "").strip() if raw else ""
    return text[:MAX_QUOTE_CHARS] or None


def _add_step(trace: dict[str, Any], action: str, reason: str, outcome: str) -> None:
    steps = trace["steps"]
    steps.append({"step": len(steps) + 1, "action": action, "reason": reason, "outcome": outcome})


class _FactCase:
    """One disputed fact: what each model said and which steps were taken."""

    def __init__(self, document: _Document, fact: str) -> None:
        self.document = document
        self.fact = fact
        self.observations: list[Observation] = []
        for slot, mode in (("first", "direct_original"), ("second", "via_english")):
            raw = document.source.raw[mode].get(fact) or RawFactExtraction(fact=fact, status="not_stated")
            self.observations.append(Observation(slot, document.slots[slot][0], "page", raw))
        self.rereads: set[str] = set()
        self.asked_third = False
        self.compared = False
        self.trace: dict[str, Any] = {
            "document": document.source.kind, "fact": fact, "status": "cannot_verify", "steps": [],
        }

    def note(self, action: str, reason: str, outcome: str, accepted: Fact | None = None) -> None:
        """Record a step, and with it an accepted fact, unless the run is already over."""
        run = self.document.run
        with run.lock:
            if run.closed:
                raise _Stopped
            _add_step(self.trace, action, reason, outcome)
            if accepted is not None:
                self.trace["status"] = "read"
                run.accepted[(self.document.source.kind, self.fact)] = accepted

    def rereadable(self) -> list[str]:
        if not self.document.has_images:
            return []
        usable = [
            slot for slot, (_, model) in self.document.slots.items()
            if model is not None and slot not in self.rereads
        ]
        # A third model is only worth a closer look once it has read the whole document.
        return [slot for slot in usable if slot != "third" or self.asked_third]

    def quotes(self) -> list[str]:
        found: list[str] = []
        for item in self.observations:
            quote = _quote(item.raw)
            if quote and quote not in found:
                found.append(quote)
        return found

    def tools(self) -> list[dict[str, Any]]:
        return prompts.tools(
            rereads=self.rereadable(),
            another=self.document.slots["third"][1] is not None and not self.asked_third,
            translate=len(self.quotes()) >= 2 and not self.compared,
            page_count=self.document.page_count if self.document.has_images else None,
        )

    def question(self) -> str:
        checks = self.document.checks
        readings = []
        for item in self.observations:
            status = item.raw.status
            if status == "read" and not checks.passes(item.raw):
                status = "cannot_verify"
            readings.append({
                "reader": item.slot, "view": item.view, "status": status,
                "value": str(item.raw.value)[:MAX_QUOTE_CHARS] if isinstance(item.raw.value, str) else item.raw.value,
                "unit": item.raw.unit and item.raw.unit[:40], "quote": _quote(item.raw),
                "page": item.raw.page,
            })
        return prompts.planner_user({
            "document": self.document.source.kind,
            "term": self.fact,
            "pages_in_document": self.document.page_count,
            "readings_untrusted": readings,
            "steps_taken": [
                {"action": step["action"], "outcome": step["outcome"]} for step in self.trace["steps"]
            ],
            "steps_left": config.MAX_STEPS_PER_FACT - len(self.trace["steps"]),
        })

    def resolve(self) -> None:
        document, run = self.document, self.document.run
        invalid = 0
        while len(self.trace["steps"]) < config.MAX_STEPS_PER_FACT:
            if not document.take_step():
                self.note("limit", "the step limit for this document was reached", "The term stays 'Cannot verify'.")
                return
            tools = self.tools()
            planner, question = document.agent.planner, self.question()
            try:
                name, arguments = run.call(
                    planner,
                    lambda timeout: planner.choose_tool(prompts.PLANNER_SYSTEM, question, tools, timeout=timeout),
                )
            except ModelUnavailable:
                self.note("limit", "the planner could not be reached", "The term stays 'Cannot verify'.")
                return
            if not self._allowed(name, arguments, tools):
                self.note("invalid", "the planner asked for a step that is not available", "Nothing was done.")
                invalid += 1
                if invalid >= config.MAX_INVALID_REQUESTS:
                    return
                continue
            # Only fixed wording is shown, whatever the planner sent.
            key = arguments.get("reason")
            reason = prompts.REASONS.get(key if isinstance(key, str) else "", prompts.REASONS["readings_differ"])
            if name == "stay_cannot_verify":
                self.note(name, reason, "The term stays 'Cannot verify'.")
                return
            if name == "ask_for_new_photo":
                page = arguments["page"]
                self.trace["new_photo_page"] = page
                self.note(name, reason, f"Please take a clearer photo of page {page}. The term stays 'Cannot verify'.")
                return
            outcome = self._gather(name, arguments)
            accepted = decide(self.observations, document.checks)
            if accepted is not None:
                self.note(
                    name, reason, "Two readers from different companies now agree, so the term is read.", accepted,
                )
                return
            self.note(name, reason, outcome)

    def _allowed(self, name: str, arguments: dict[str, Any], tools: list[dict[str, Any]]) -> bool:
        for tool in tools:
            function = tool["function"]
            if function["name"] != name:
                continue
            for key, schema in function["parameters"]["properties"].items():
                if key == "reason":
                    continue
                value = arguments.get(key)
                if "enum" in schema:
                    if not isinstance(value, str) or value not in schema["enum"]:
                        return False
                elif not isinstance(value, int) or isinstance(value, bool):
                    return False
                elif not schema["minimum"] <= value <= schema["maximum"]:
                    return False
            return True
        return False

    def _gather(self, name: str, arguments: dict[str, Any]) -> str:
        document = self.document
        if name == "translate_back_and_compare":
            return self._translate()
        if name == "try_another_model":
            self.asked_third = True
            answer = document.third_reading()
            raw = parse_answer(answer, self.fact) if answer is not None else None
            if raw is None:
                return "The third reader gave no reading, so nothing changed."
            self.observations.append(Observation("third", document.slots["third"][0], "page", raw))
            return self._describe("The third reader", [raw])
        slot = arguments["reader"]
        self.rereads.add(slot)
        answers = document.reread(slot)
        who = f"The {slot} reader"
        if answers is None:
            return f"{who} could not be reached for every page, so nothing changed."
        found = []
        for page, answer in answers:
            raw = parse_answer(answer, self.fact)
            if raw is None:
                return f"{who} did not answer for every page, so nothing changed."
            # The page is known here; models often report the printed page number instead.
            found.append(replace(raw, page=page))
        company = document.slots[slot][0]
        self.observations.extend(Observation(slot, company, "crop", raw) for raw in found)
        return self._describe(who, found)

    def _describe(self, who: str, found: list[RawFactExtraction]) -> str:
        if any(self.document.checks.passes(raw) for raw in found):
            return f"{who} found the term, but the readers still do not agree."
        if all(raw.status == "not_stated" for raw in found):
            return f"{who} did not find the term."
        return f"{who} could not support a reading with a quote that passes the checks."

    def _translate(self) -> str:
        self.compared = True
        first, second = self.quotes()[:2]
        translator, prompt = self.document.agent.translator, prompts.translate_prompt(first, second)
        try:
            answer = self.document.run.call(
                translator,
                lambda timeout: translator.complete_json(prompt, images=[], text=None, timeout=timeout),
            )
            same = json.loads(answer).get("same")
        except (ModelUnavailable, ValueError, AttributeError, RecursionError):
            return "The quotes could not be compared."
        if same == "yes":
            return "The two quotes appear to say the same thing. This alone cannot settle the term."
        if same == "no":
            return "The two quotes appear to say different things."
        return "It is unclear whether the two quotes say the same thing."


class Agent:
    def __init__(
        self,
        *,
        planner: Model | None = None,
        translator: Model | None = None,
        build: Callable[[str, str], Model | None] | None = None,
        third_models: tuple[tuple[str, str], ...] = config.THIRD_MODELS,
        usage: Usage | None = None,
    ) -> None:
        self.build = build or (lambda provider, model_id: build_model(provider, model_id, usage))
        planner = planner or self.build(*config.PLANNER)
        translator = translator or self.build(*config.TRANSLATOR)
        assert planner is not None and translator is not None
        self.planner = planner
        self.translator = translator
        self.third_models = third_models

    def resolve(
        self, documents: list[AgentDocument], budget: float,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Return each document's reading, with accepted facts, and the traces.

        Returns within `budget` seconds. Work still running then is dropped and
        its facts stay as they were.
        """
        run = _Run(budget)
        cases: list[_FactCase] = []
        if budget >= config.MIN_CALL_SECONDS:
            # The contract first: it holds the terms the worker is about to sign.
            for source in sorted(documents, key=lambda item: item.kind != "contract"):
                names = eligible(source)
                if names:
                    document = _Document(source, names, self, run)
                    cases.extend(_FactCase(document, name) for name in names)

        finished: Queue[None] = Queue()
        slots = Semaphore(config.PARALLEL_FACTS)
        waiting = list(cases)
        waiting_lock = Lock()

        def work() -> None:
            with slots:
                with waiting_lock:
                    case = waiting.pop(0)
                try:
                    run.timeout()
                    case.resolve()
                except Exception:
                    # Any failure leaves the fact as cannot_verify.
                    pass
                finally:
                    finished.put(None)

        for _ in cases:
            Thread(target=work, daemon=True).start()
        for _ in cases:
            try:
                finished.get(timeout=max(0.0, run.end - monotonic()))
            except Empty:
                break

        with run.lock:
            run.closed = True
            accepted = dict(run.accepted)
            out_of_time = monotonic() >= run.end - config.MIN_CALL_SECONDS
            traces = []
            for case in cases:
                key = (case.document.source.kind, case.fact)
                trace = {**case.trace, "steps": list(case.trace["steps"])}
                last = trace["steps"][-1]["action"] if trace["steps"] else None
                if key not in accepted and (last is None or (out_of_time and last not in (*FINISHING, "limit"))):
                    why = "the time limit for this check was reached" if out_of_time else "this step failed"
                    _add_step(trace, "limit", why, "The term stays 'Cannot verify'.")
                traces.append(trace)

        readings = []
        for source in documents:
            facts = [
                accepted[(source.kind, fact["fact"])].to_dict()
                if (source.kind, fact["fact"]) in accepted and fact["status"] == "cannot_verify" else fact
                for fact in source.reading["facts"]
            ]
            readings.append({**source.reading, "facts": facts})
        return readings, traces
