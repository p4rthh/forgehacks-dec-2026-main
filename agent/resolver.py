"""The loop: a model picks each next step, code in agent/rules.py decides.

Only facts left as cannot_verify are touched. Every failure, timeout or limit
leaves the fact exactly as the normal two readings left it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
from threading import Lock, Semaphore, Thread
from time import monotonic
from typing import Any, Callable, TypeVar

from agent import config, gate, next_steps, prompts
from agent.models import Model, ModelUnavailable, Usage, build_model
from agent.pages import READ_PDF_DPI, ZOOM_PDF_DPI, bands, full_page, render_pages
from agent.rules import Observation, decide
from reader.schema import FACT_NAMES, Fact, RawFactExtraction, ReadMode

SLOT_MODES: dict[str, ReadMode] = {"first": "direct_original", "second": "via_english", "third": "direct_original"}
# Settled first when the document's step limit is shared out.
PRIORITY = (
    "basic_pay", "total_pay", "allowances", "daily_hours", "days_off",
    "recruitment_fees_paid_by", "passport_kept_by_employer", "deductions_permitted",
    "contract_length_months", "probation_days", "job_title",
)
FINISHING = ("ask_for_new_photo", "stay_cannot_verify")
LANGUAGES = ("en", "hi", "ar")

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
    # Neither model found anything: the reader's own rule made this "cannot verify", not a dispute.
    silent = {
        name for name in disputed
        if all((raw := document.raw[mode].get(name)) is None or raw.status == "not_stated"
               for mode in ("direct_original", "via_english"))
    }
    return [name for name in PRIORITY if name in disputed - silent and name in FACT_NAMES]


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
    # "false" as text would otherwise count as true.
    header, conditional = entry.get("from_header"), entry.get("conditional_only")
    if not isinstance(header, (bool, type(None))) or not isinstance(conditional, (bool, type(None))):
        return None
    return RawFactExtraction(
        fact=fact, status=entry["status"], value=value, unit=unit, source_text=quote,
        page=page if isinstance(page, int) and not isinstance(page, bool) else None,
        from_header=header is True,
        conditional_only=conditional is True,
    )


class _Stopped(Exception):
    """The time budget is spent."""


class _CallLimit(ModelUnavailable):
    """This check has made all the model calls it may."""


class _Run:
    """Time limit, counts and results shared by every fact of one check."""

    def __init__(self, budget: float) -> None:
        self.end = monotonic() + budget
        self.lock = Lock()
        self.closed = False
        self.accepted: dict[tuple[str, str], Fact] = {}
        self.rate_limited: set[str] = set()
        self.made = 0  # model calls
        self.refused = 0  # steps the planner asked for that code refused
        self._calls = Semaphore(config.PARALLEL_CALLS)

    def call(self, model: Model, request: Callable[[float], Answer]) -> Answer:
        """Make one paced model call. A rate limited provider is not asked again."""
        if not self._calls.acquire(timeout=self.timeout()):
            raise _Stopped
        try:
            if model.provider in self.rate_limited:
                raise ModelUnavailable("rate limited", rate_limited=True)
            if not gate.may_call(model.provider):
                raise ModelUnavailable("not allowed")
            with self.lock:
                if self.made >= config.MAX_MODEL_CALLS:
                    raise _CallLimit("call limit")
                self.made += 1
            return request(self.timeout())
        except ModelUnavailable as exc:
            if exc.rate_limited:
                self.rate_limited.add(model.provider)
            raise
        finally:
            self._calls.release()

    def refuse(self, count: int) -> None:
        with self.lock:
            self.refused += count

    def dropped(self) -> bool:
        """Too many refused steps: the planner is not listened to again."""
        with self.lock:
            return self.refused >= config.MAX_REFUSED_STEPS

    def timeout(self) -> float:
        left = self.end - monotonic()
        if self.closed or left < config.MIN_CALL_SECONDS:
            raise _Stopped
        return min(config.CALL_TIMEOUT_SECONDS, left)


class _Document:
    def __init__(self, source: AgentDocument, disputed: list[str], agent: "Agent", run: _Run) -> None:
        self.source = source
        self.disputed = disputed
        self.agent = agent
        self.run = run
        self.promise = source.kind == "promise"
        # It goes into a prompt, so only a known code may.
        language = source.reading.get("language_hint")
        self.language = language if language in LANGUAGES else ("en" if self.promise else "ar")
        self.page_count = int(source.reading.get("page_count") or 1)
        self.has_images = source.contents is not None
        self.checks = next_steps.checks_for(source)
        self.data = None if self.has_images else gate.document_data(source.text or "")
        self.steps = 0
        # A reply was thrown away, and it might have held the answer that objects.
        self.tainted = False
        self.looked: set[str] = set()  # slots that have reread
        self.asked_third = False
        self._images_lock = Lock()
        self._images: dict[int, list[Any]] = {}

        self.slots: dict[str, tuple[str | None, Model | None]] = {}
        for slot, key in (("first", "model_a"), ("second", "model_b")):
            provider, _, model_id = str(source.reading.get(key) or "").partition(":")
            self.slots[slot] = (config.company_of(model_id), agent.build(provider, model_id))
        companies = {company for company, _ in self.slots.values()}
        self.slots["third"] = (None, None)
        # A third reader needs the pages or the whole pasted text.
        if None not in companies and (self.has_images or self.data is not None):
            for provider, model_id in agent.third_models:
                company = config.company_of(model_id)
                if company is not None and company not in companies:
                    self.slots["third"] = (company, agent.build(provider, model_id))
                    break

    def take_step(self) -> bool:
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

    def third_reading(self) -> str:
        """The third model's reading of the whole document."""
        model = self.slots["third"][1]
        assert model is not None
        pages = [full_page(image) for image in self.images(READ_PDF_DPI)] if self.has_images else []
        prompt = prompts.reading_prompt(SLOT_MODES["third"], self.language, promise=self.promise)
        if not self.has_images:
            prompt = f"{prompt}\n\n{prompts.DATA_FIELD}"
        return self.run.call(
            model, lambda timeout: model.complete_json(prompt, images=pages, text=self.data, timeout=timeout),
        )

    def accepts(self, answer: str) -> bool:
        if gate.reply_ok(answer):
            return True
        self.tainted = True
        return False

    def reread(self, slot: str) -> list[tuple[int, str]] | None:
        """One model's answers about the disputed facts, from larger sections of every page.

        Returns None, meaning no reading at all, if any page could not be read:
        the missing page might be the one that says otherwise.
        """
        model = self.slots[slot][1]
        assert model is not None
        pages = self.images(ZOOM_PDF_DPI)
        prompt = prompts.reread_prompt(self.disputed, SLOT_MODES[slot], self.language, promise=self.promise)
        answers: list[str | None] = [None] * len(pages)

        def read_page(index: int) -> None:
            try:
                images = bands(pages[index])
                answers[index] = self.run.call(
                    model, lambda timeout: model.complete_json(prompt, images=images, text=None, timeout=timeout),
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
        self.picked: str | None = None  # the next step the planner chose, if it did
        self.invalid = 0
        self.done = False
        self.trace: dict[str, Any] = {
            "document": document.source.kind, "fact": fact, "status": "cannot_verify", "steps": [],
        }

    def note(
        self, action: str, reason: str, outcome: str, *,
        accepted: Fact | None = None, photo: int | None = None, done: bool = False,
        picked: str | None = None,
    ) -> None:
        """Record a step, and with it its result, unless the run is already over."""
        run = self.document.run
        with run.lock:
            if run.closed:
                raise _Stopped
            _add_step(self.trace, action, reason, outcome)
            # The fact ends in the same moment as its last step, so a timeout cannot split them.
            self.done = self.done or done
            self.picked = picked or self.picked
            if photo is not None:
                self.trace["new_photo_page"] = photo
            if accepted is not None:
                self.trace["status"] = "read"
                run.accepted[(self.document.source.kind, self.fact)] = accepted
                self.done = True

    def wasted(self, reason: str) -> None:
        """A round that gave this fact no usable step. Too many end the fact."""
        self.invalid += 1
        self.note("invalid", reason, "Nothing was done.", done=self.invalid >= config.MAX_INVALID_REQUESTS)

    def options(self) -> list[tuple[str, int | None]]:
        """The next steps that fit what has been read of this fact so far."""
        document = self.document
        readings = next_steps.seen(self.observations, document.checks)
        return next_steps.options(self.fact, readings, document.page_count, document.has_images)

    def view(self) -> dict[str, Any]:
        """What the planner is told: what code worked out, and no text from any document or reader."""
        checks = self.document.checks
        supported = [item for item in self.observations if checks.passes(item.raw)]
        (default, _), *others = self.options()
        return {
            "term": self.fact,
            "readings": [
                {"reader": item.slot, "view": item.view, "found": item.found, "page": item.page}
                for item in next_steps.seen(self.observations, checks)
            ],
            "supported_readings_agree": (
                all(checks.agree(supported[0], item) for item in supported[1:]) if len(supported) > 1 else None
            ),
            "default_next_step": default,
            # A new photo has its own tool, ask_for_new_photo.
            "next_steps": [action for action, _ in others if action != "retake_page"],
            "steps_taken": [{"action": step["action"], "outcome": step["outcome"]} for step in self.trace["steps"]],
        }

    def describe(self, who: str, found: list[RawFactExtraction]) -> str:
        if any(self.document.checks.passes(raw) for raw in found):
            return f"{who} found the term, but the readers still do not agree."
        if all(raw.status == "not_stated" for raw in found):
            return f"{who} did not find the term."
        return f"{who} could not support a reading with a quote that passes the checks."


class _Rounds:
    """Ask the planner once per round for every open fact of one document."""

    def __init__(self, document: _Document, cases: list[_FactCase]) -> None:
        self.document = document
        self.cases = cases

    def open(self) -> list[_FactCase]:
        return [case for case in self.cases if not case.done]

    def stop(self, reason: str) -> None:
        for case in self.open():
            case.note("limit", reason, "The term stays 'Cannot verify'.", done=True)

    def tools(self, cases: list[_FactCase]) -> list[dict[str, Any]]:
        document = self.document
        usable = [
            slot for slot, (_, model) in document.slots.items()
            if model is not None and slot not in document.looked
            # A third model is only worth a closer look once it has read the whole document.
            and (slot != "third" or document.asked_third)
        ] if document.has_images else []
        options = {case.fact: [action for action, _ in case.options()] for case in cases}
        return prompts.tools(
            terms=[case.fact for case in cases],
            rereads=usable,
            another=document.slots["third"][1] is not None and not document.asked_third,
            retakes=[fact for fact, actions in options.items() if "retake_page" in actions],
            next_steps=[
                action for action in next_steps.ACTIONS
                if action != "retake_page" and any(action in actions for actions in options.values())
            ],
        )

    def run(self) -> None:
        document, run = self.document, self.document.run
        # One round gives each fact at most one step, so this is the per-fact limit.
        for _ in range(config.MAX_STEPS_PER_FACT):
            cases = self.open()
            if not cases:
                return
            if run.dropped():
                self.stop("the planner asked for too many steps that are not available")
                return
            if document.steps >= config.MAX_STEPS_PER_DOCUMENT:
                self.stop("the step limit for this document was reached")
                return
            tools = self.tools(cases)
            planner = document.agent.planner
            question = prompts.planner_user({
                "document": document.source.kind,
                "pages_in_document": document.page_count,
                "open_terms": [case.view() for case in cases],
            })
            try:
                calls = run.call(
                    planner,
                    lambda timeout: planner.choose_tools(prompts.PLANNER_SYSTEM, question, tools, timeout=timeout),
                )
            except _CallLimit:
                self.stop("the call limit for this check was reached")
                return
            except ModelUnavailable:
                self.stop("the planner could not be reached")
                return
            self._round(cases, calls, tools)

    def _round(
        self, cases: list[_FactCase], calls: list[tuple[str, dict[str, Any]]], tools: list[dict[str, Any]],
    ) -> None:
        """Carry out one call per fact."""
        document = self.document
        by_term = {case.fact: case for case in cases}
        chosen: list[tuple[_FactCase, str, dict[str, Any]]] = []
        seen: set[str] = set()
        refused: set[str] = set()
        for name, arguments in calls:
            term = arguments.get("term")
            case = by_term.get(term) if isinstance(term, str) else None
            if case is None or case.fact in seen:
                # A term that is not open, or a second call for one.
                document.run.refuse(1)
                continue
            seen.add(case.fact)
            fits = _allowed(name, arguments, tools) and (
                "next_step" not in arguments or arguments["next_step"] in [action for action, _ in case.options()]
            )
            if not fits:
                refused.add(case.fact)
                document.run.refuse(1)
                continue
            if not document.take_step():
                case.note(
                    "limit", "the step limit for this document was reached", "The term stays 'Cannot verify'.",
                    done=True,
                )
                continue
            chosen.append((case, name, arguments))

        if document.run.dropped():
            # Nothing from this reply is carried out; code finishes.
            for case in self.open():
                if case.fact in refused:
                    case.wasted("the planner asked for a step that is not available")
            self.stop("the planner asked for too many steps that are not available")
            return

        asked = {case.fact: (name, arguments) for case, name, arguments in chosen}

        def worded(arguments: dict[str, Any]) -> str:
            # Only fixed wording is shown, whatever the planner sent.
            key = arguments.get("reason")
            return prompts.REASONS.get(key if isinstance(key, str) else "", prompts.REASONS["readings_differ"])

        # Steps that end a fact need no look, so they are recorded before waiting for one.
        for case in cases:
            if case.done:
                continue
            name, arguments = asked.get(case.fact, (None, {}))
            if name == "stay_cannot_verify":
                case.note(
                    name, worded(arguments), "The term stays 'Cannot verify'.", done=True,
                    picked=arguments.get("next_step"),
                )
            elif name == "ask_for_new_photo":
                # The page is the one code has evidence for; the planner cannot name one.
                page = dict(case.options())["retake_page"]
                outcome = f"Please send a new photo of page {page}. The term stays 'Cannot verify'."
                case.note(name, worded(arguments), outcome, photo=page, done=True, picked="retake_page")
            elif name is None and case.invalid + 1 >= config.MAX_INVALID_REQUESTS:
                case.wasted(
                    "the planner asked for a step that is not available" if case.fact in refused
                    else "the planner chose no step for this term"
                )

        looks = self._look(chosen)
        for case in cases:
            if case.done:
                continue
            name, arguments = asked.get(case.fact, (None, {}))
            reason = worded(arguments)
            # Every new answer counts for every open fact, whoever asked for it.
            added: dict[str, list[Observation]] = {}
            outcomes = {}
            for look, (observations, failed) in looks.items():
                if failed is not None:
                    outcomes[look] = failed
                    continue
                found = observations.get(case.fact, [])
                added[look] = found
                case.observations.extend(found)
                who = f"The {look} reader" if look != "another" else "The third reader"
                outcomes[look] = (
                    case.describe(who, [item.raw for item in found]) if found
                    else f"{who} gave no reading for this term, so nothing changed."
                )
            accepted = None if document.tainted else decide(case.observations, document.checks)
            own = arguments["reader"] if name == "reread_line" else "another" if name == "try_another_model" else None
            if accepted is not None:
                # Name the look that settled it, which may be one asked for another fact.
                needed = [
                    look for look, found in added.items()
                    if decide([item for item in case.observations if item not in found], document.checks) is None
                ] or list(added)
                if own not in needed:
                    name = "try_another_model" if needed[:1] == ["another"] else "reread_line"
                    reason = "the same look was asked for another term"
                case.note(
                    name, reason, "Two readers from different companies now agree, so the term is read.",
                    accepted=accepted,
                )
            elif case.fact in refused:
                case.wasted("the planner asked for a step that is not available")
            elif name is None:
                case.wasted("the planner chose no step for this term")
            else:
                case.note(name, reason, outcomes.get(own, "No answer came in time, so nothing changed."))


    def _look(
        self, chosen: list[tuple[_FactCase, str, dict[str, Any]]],
    ) -> dict[str, tuple[dict[str, list[Observation]], str | None]]:
        """Make each requested look once: per look, the observations per fact, or why none."""
        document = self.document
        wanted: list[str] = []
        for _, name, arguments in chosen:
            look = arguments["reader"] if name == "reread_line" else "another" if name == "try_another_model" else None
            if look is not None and look not in wanted:
                wanted.append(look)
        results: dict[str, tuple[dict[str, list[Observation]], str | None]] = {}

        def gather(look: str) -> None:
            try:
                results[look] = self._third() if look == "another" else self._reread(look)
            except Exception:
                who = "The third reader" if look == "another" else f"The {look} reader"
                results[look] = ({}, f"{who} gave no reading, so nothing changed.")

        for look in wanted:
            if look == "another":
                document.asked_third = True
            else:
                document.looked.add(look)
        threads = [Thread(target=gather, args=(look,), daemon=True) for look in wanted]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=max(0.0, document.run.end - monotonic()))
        return {look: results[look] for look in wanted if look in results}

    def _third(self) -> tuple[dict[str, list[Observation]], str | None]:
        answer = self.document.third_reading()
        if not self.document.accepts(answer):
            return {}, "The third reader gave no reading, so nothing changed."
        company = self.document.slots["third"][0]
        found = {}
        for case in self.cases:
            raw = parse_answer(answer, case.fact)
            if raw is not None:
                found[case.fact] = [Observation("third", company, "page", raw)]
        return found, None

    def _reread(self, slot: str) -> tuple[dict[str, list[Observation]], str | None]:
        answers = self.document.reread(slot)
        if answers is None:
            return {}, f"The {slot} reader could not be reached for every page, so nothing changed."
        if not all([self.document.accepts(answer) for _, answer in answers]):
            return {}, f"The {slot} reader gave no reading, so nothing changed."
        company = self.document.slots[slot][0]
        found = {}
        for case in self.cases:
            readings = [(page, parse_answer(answer, case.fact)) for page, answer in answers]
            if any(raw is None for _, raw in readings):
                continue
            # The page is known here; models often report the printed page number instead.
            found[case.fact] = [
                Observation(slot, company, "crop", replace(raw, page=page)) for page, raw in readings
            ]
        return found, None


def _allowed(name: str, arguments: dict[str, Any], tools: list[dict[str, Any]]) -> bool:
    """An offered tool, with exactly its arguments, each one of the values offered."""
    for tool in tools:
        function = tool["function"]
        if function["name"] != name:
            continue
        schema = function["parameters"]["properties"]
        if not set(function["parameters"]["required"]) <= set(arguments) <= set(schema):
            return False
        return all(isinstance(value, str) and value in schema[key]["enum"] for key, value in arguments.items())
    return False


class Agent:
    def __init__(
        self,
        *,
        planner: Model | None = None,
        build: Callable[[str, str], Model | None] | None = None,
        third_models: tuple[tuple[str, str], ...] = config.THIRD_MODELS,
        usage: Usage | None = None,
    ) -> None:
        self.build = build or (lambda provider, model_id: build_model(provider, model_id, usage))
        planner = planner or self.build(*config.PLANNER)
        assert planner is not None
        self.planner = planner
        self.third_models = third_models

    def resolve(
        self, documents: list[AgentDocument], budget: float,
        looked: dict[tuple[str, str], tuple[list[Observation], str | None]] | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Return each document's reading, with accepted facts, and the traces.

        `looked` is filled with what was read of each fact and the next step the
        planner picked, for agent/next_steps.py.

        Returns within `budget` seconds. Work still running then is dropped and
        its facts stay as they were.
        """
        run = _Run(budget)
        cases: list[_FactCase] = []
        rounds: list[_Rounds] = []
        if budget >= config.MIN_CALL_SECONDS:
            # The contract first: it holds the terms the worker is about to sign.
            for source in sorted(documents, key=lambda item: item.kind != "contract"):
                names = eligible(source)
                if names:
                    document = _Document(source, names, self, run)
                    own = [_FactCase(document, name) for name in names]
                    cases.extend(own)
                    rounds.append(_Rounds(document, own))

        def work(one: _Rounds) -> None:
            try:
                one.run()
            except Exception:
                # Any failure leaves the facts still open as cannot_verify.
                pass

        threads = [Thread(target=work, args=(one,), daemon=True) for one in rounds]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=max(0.0, run.end - monotonic()))

        with run.lock:
            run.closed = True
            accepted = dict(run.accepted)
            out_of_time = monotonic() >= run.end - config.MIN_CALL_SECONDS
            traces = []
            for case in cases:
                key = (case.document.source.kind, case.fact)
                trace = {**case.trace, "steps": list(case.trace["steps"])}
                last = trace["steps"][-1]["action"] if trace["steps"] else None
                # A fact that already ended keeps its own last step.
                cut_short = out_of_time and not case.done and last not in (*FINISHING, "limit")
                if key not in accepted and (last is None or cut_short):
                    why = (
                        "the time limit for this check was reached" if out_of_time
                        else "no step settled this term"
                    )
                    _add_step(trace, "limit", why, "The term stays 'Cannot verify'.")
                traces.append(trace)
                if looked is not None:
                    looked[key] = (list(case.observations), case.picked)

        readings = []
        for source in documents:
            facts = [
                accepted[(source.kind, fact["fact"])].to_dict()
                if (source.kind, fact["fact"]) in accepted and fact["status"] == "cannot_verify" else fact
                for fact in source.reading["facts"]
            ]
            readings.append({**source.reading, "facts": facts})
        return readings, traces
