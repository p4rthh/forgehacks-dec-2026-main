"""Check what the agent asks to include, and write every sentence from the stored case.

The model chooses which facts, warnings, sources and questions go in. It never
writes text: a check on free text could not catch a reversed claim. Code then
adds anything important the model left out, so no warning can go missing.
"""

from __future__ import annotations

import copy
import re
from typing import Literal, NotRequired, TypedDict

from agent_guard import Guard, plain_text
from api.formats import ComparedFact, Fact
from case_agent import text
from case_agent.inputs import BriefCase, BriefInput, matched_on
from case_agent.sources import Passage, covers, passages
from engine.compare import is_free_housing
from engine.warnings import INDICATOR_SOURCES

CHANGE_CATEGORIES = ("changed", "omitted", "contract_only")
# Most serious first, so the helper reads passport and money before the rest.
PRIORITY = (
    "passport_kept_by_employer", "recruitment_fees_paid_by", "basic_pay", "allowances", "total_pay",
    "deductions_permitted", "daily_hours", "days_off", "job_title", "contract_length_months",
    "probation_days",
)
MAX_SUMMARY = 3
MAX_ITEMS = 40  # in one write_section call
MAX_BAD_OUTPUT = 2  # more failed sentences than this and code writes the brief again
ITEM_FIELDS = frozenset({"ref", "promise", "contract", "source_id", "quote", "cases", "variant", "document"})
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


class Sentence(TypedDict):
    section: str
    en: str
    hi: str
    ids: list[str]  # "case:<id>", "fact:<name>", "warning:<n>"
    by: Literal["agent", "code"]


class Stats(TypedDict):
    written: int
    by_agent: int
    by_code: int
    removed: int
    removed_reasons: list[str]


class Brief(TypedDict):
    case_id: str
    case_date: str
    invented: bool
    status: Literal["draft", "approved"]
    approved_by: str | None
    notice_en: str
    notice_hi: str
    sections: dict[str, list[Sentence]]
    stats: Stats
    run: NotRequired[dict]  # how the agent run ended; set by the agent


class Rejected(ValueError):
    """An item the model asked for that the case or the sources do not support."""


def category(row: ComparedFact | None) -> str:
    """changed, omitted, contract_only, same, unstated or unverified."""
    if row is None:
        return "unverified"
    promise, contract = row["promise"]["status"], row["contract"]["status"]
    if "cannot_verify" in (row["status"], promise, contract):
        return "unverified"
    if row["status"] == "missing":
        if (promise, contract) == ("read", "not_stated"):
            return "omitted"
        if (promise, contract) == ("not_stated", "read"):
            return "contract_only"
        return "unstated" if (promise, contract) == ("not_stated", "not_stated") else "unverified"
    return row["status"] if (promise, contract) == ("read", "read") else "unverified"


def direction(row: ComparedFact, facts: dict[str, ComparedFact]) -> str:
    """The stored direction, except where the engine's total counts cash only.

    Swapping free housing for cash raises or lowers the cash total without
    showing whether the worker is better or worse off.
    """
    found = row.get("change_direction", "undetermined")
    if row["fact"] == "total_pay" and "allowances" in facts:
        housing = tuple(is_free_housing(facts["allowances"][side]["value"]) for side in ("promise", "contract"))
        if (found, housing) in (("better", (True, False)), ("worse", (False, True))):
            return "undetermined"
    return found


def shown_value(side: Fact) -> text.Pair | None:
    """The value of one side in both languages, or None when it cannot be shown."""
    if side["status"] != "read":
        return None
    name, value = side["fact"], side["value"]
    if value is None:
        return None
    if isinstance(value, bool):
        return text.CHOICES["yes" if value else "no"]
    if isinstance(value, (int, float)):
        return text.amount(value, side["unit"])
    if name == "job_title":  # only titles from the fixed list get this far
        return f"“{value}”", f"“{value}”"
    return text.CHOICES.get(value)


def _fill(pair: text.Pair, **values: str | text.Pair) -> text.Pair:
    return tuple(
        pair[i].format(**{k: v if isinstance(v, str) else v[i] for k, v in values.items()})
        for i in range(2)
    )


def change_body(row: ComparedFact, facts: dict[str, ComparedFact]) -> text.Pair:
    """The sentence for one changed, omitted or contract-only fact."""
    kind, label = category(row), text.FACT_LABELS[row["fact"]]
    promise, contract = shown_value(row["promise"]), shown_value(row["contract"])
    if kind == "omitted":
        return (_fill(text.OMITTED, label=label, promise=promise) if promise
                else _fill(text.OMITTED_NO_VALUE, label=label))
    if kind == "contract_only":
        return (_fill(text.CONTRACT_ONLY, label=label, contract=contract) if contract
                else _fill(text.CONTRACT_ONLY_NO_VALUE, label=label))
    body = (_fill(text.CHANGED, label=label, promise=promise, contract=contract) if promise and contract
            else _fill(text.CHANGED_NO_VALUE, label=label))
    tail = text.DIRECTIONS[direction(row, facts)]
    return f"{body[0]} {tail[0]}", f"{body[1]} {tail[1]}"


def numbers(sentence: str) -> list[str]:
    return sorted(re.findall(r"\d+(?:\.\d+)?", sentence.translate(_DIGITS)))


def _strict_equal(given: object, stored: object) -> bool:
    if stored is None or given is None:
        return stored is None and given is None
    if isinstance(stored, bool) or isinstance(given, bool):
        return given is stored
    if isinstance(stored, (int, float)):
        return isinstance(given, (int, float)) and given == stored
    return given == stored


class Builder:
    """Collects checked sentences for one case."""

    def __init__(self, data: BriefInput, *, invented: bool | None = None):
        """``invented`` is for a caller who cannot trust the cases' own flags."""
        self.invented = invented
        self.case: BriefCase = data["case"]
        self.facts = {row["fact"]: row for row in self.case["facts"]}
        # Only earlier or same-day cases that share a recruiter detail count as related.
        self.related: list[tuple[str, BriefCase, list[str]]] = []
        for other in sorted(data["matches"], key=lambda c: (c["openedOn"], c["id"])):
            shared = matched_on(self.case, other)
            if shared and other["openedOn"] <= self.case["openedOn"]:
                self.related.append((f"match{len(self.related) + 1}", other, shared))
        self.passages: dict[str, Passage] = {p["source_id"]: p for p in passages()}
        self.entries: dict[tuple[str, str], Sentence] = {}
        self.removed: list[str] = []

    # ---- lookups -----------------------------------------------------------

    def category(self, fact: str) -> str:
        return category(self.facts.get(fact))

    def _target(self, ref: object) -> tuple[str, str, int | None]:
        """Resolve "fact:<name>" or "warning:<n>" to (ref, fact, warning index)."""
        if isinstance(ref, str):
            kind, _, rest = ref.partition(":")
            if kind == "fact" and rest in text.FACT_LABELS:
                return ref, rest, None
            if kind == "warning" and rest.isdecimal() and len(rest) <= 4 and str(int(rest)) == rest \
                    and 1 <= int(rest) <= len(self.case["warnings"]):
                return ref, self.case["warnings"][int(rest) - 1]["fact"], int(rest) - 1
        raise Rejected("ref does not name a fact or warning of this case")

    def same_change(self, fact: str) -> list[tuple[BriefCase, list[str]]]:
        """Related cases with the same change in this fact as this case."""
        row = self.facts.get(fact)
        kind = category(row)
        if kind not in CHANGE_CATEGORIES:
            return []
        found = []
        for _, other, shared in self.related:
            their_facts = {item["fact"]: item for item in other["facts"]}
            theirs = their_facts.get(fact)
            if category(theirs) != kind:
                continue
            if kind == "changed" and direction(theirs, their_facts) != direction(row, self.facts):
                continue
            # With no worse or better to share, only identical terms are the same change.
            if kind == "changed" and direction(row, self.facts) == "undetermined":
                identical = ("promise", "contract")
            else:
                identical = ("contract",) if kind == "contract_only" else ()
            if not all(row[side]["value"] is not None
                       and _strict_equal(theirs[side]["value"], row[side]["value"])
                       and theirs[side]["unit"] == row[side]["unit"]
                       for side in identical):
                continue
            found.append((other, shared))
        return found

    # ---- one sentence per kind --------------------------------------------

    def _add(self, section: str, key: str, pair: text.Pair, ids: list[str], by: str) -> None:
        if (section, key) in self.entries:
            raise Rejected("this item is already in the brief")
        if numbers(pair[0]) != numbers(pair[1]):
            raise AssertionError("English and Hindi templates carry different numbers")
        self.entries[(section, key)] = {
            "section": section, "en": pair[0], "hi": pair[1],
            "ids": [f"case:{self.case['id']}", *ids], "by": by,
        }

    def key_change(self, ref: str, promise: object = None, contract: object = None,
                   by: str = "agent") -> None:
        ref, fact, warning = self._target(ref)
        if warning is not None:
            raise Rejected("key changes take a fact ref")
        if self.category(fact) not in CHANGE_CATEGORIES:
            raise Rejected("this fact is not a verified change")
        row = self.facts[fact]
        if by == "agent":
            for given, side in ((promise, row["promise"]), (contract, row["contract"])):
                # The model is never shown a job title, so it has none to give.
                stored = side["value"] if side["status"] == "read" and fact != "job_title" else None
                if not _strict_equal(given, stored):
                    raise Rejected("a value does not match the case exactly")
        self._add("key_changes", fact, change_body(row, self.facts), [ref], by)

    def warning_sign(self, ref: str, source_id: object = None, quote: object = None,
                     by: str = "agent") -> None:
        ref, fact, index = self._target(ref)
        if index is None:
            raise Rejected("warning signs take a warning ref")
        indicator = self.case["warnings"][index]["indicator"]
        if by == "agent":
            passage = self.passages.get(source_id) if isinstance(source_id, str) else None
            if passage is None or not covers(passage, fact, indicator, self.case["country"]):
                raise Rejected("that source does not cover this warning")
            if not isinstance(quote, str) or len(quote.strip()) < 20 or quote not in passage["quote"]:
                raise Rejected("the quote is not word for word in that source")
        else:
            passage = self.passages.get(f"ilo:{indicator}") if indicator in INDICATOR_SOURCES else None
        label = text.FACT_LABELS[fact]
        if indicator is None:
            pair = _fill(text.WARNING_NO_INDICATOR, label=label)
        elif passage is None:
            pair = _fill(text.WARNING_NO_SOURCE, label=label, indicator=text.INDICATORS[indicator])
        else:
            # The whole stored passage is printed: a shortened quote could change its meaning.
            pair = _fill(text.WARNING, label=label, indicator=text.INDICATORS[indicator],
                         title=passage["title"], url=passage["url"], quote=passage["quote"])
        self._add("warning_signs", ref, pair, [ref, f"fact:{fact}"], by)

    def pattern(self, ref: str, cases: object = None, by: str = "agent") -> None:
        ref, fact, _ = self._target(ref)
        same = self.same_change(fact)
        if not same:
            raise Rejected("no related case has the same change in this fact")
        if by == "agent":
            ids = [other["id"] for other, _ in same]
            aliases = {alias: other["id"] for alias, other, _ in self.related}
            if not isinstance(cases, list) or not all(isinstance(c, str) for c in cases) \
                    or sorted(aliases.get(c, "") for c in cases) != sorted(ids):
                raise Rejected("list exactly the cases that have the same change")
        head = _fill(text.PATTERN, label=text.FACT_LABELS[fact])
        parts = [head, _fill(text.PATTERN_THIS, date=self.case["openedOn"], body=change_body(self.facts[fact], self.facts))]
        for other, shared in same:
            matched = tuple(text.AND[i].join(text.MATCHED_ON[s][i] for s in shared) for i in range(2))
            their_facts = {item["fact"]: item for item in other["facts"]}
            parts.append(_fill(text.PATTERN_OTHER, case_id=other["id"], date=other["openedOn"],
                               matched=matched, body=change_body(their_facts[fact], their_facts)))
        pair = ("".join(p[0] for p in parts), "".join(p[1] for p in parts))
        self._add("pattern", fact, pair,
                  [f"fact:{fact}", *(f"case:{other['id']}" for other, _ in same)], by)

    def question(self, ref: str, variant: object, by: str = "agent") -> None:
        ref, fact, _ = self._target(ref)
        if not isinstance(variant, str) or variant not in text.QUESTIONS:
            raise Rejected("unknown question variant")
        kind = self.category(fact)
        allowed = {
            "clearer_copy": kind == "unverified",
            "told_before": kind in CHANGE_CATEGORIES,
            "signed": kind in CHANGE_CATEGORIES,
            "paid": fact in ("recruitment_fees_paid_by", "deductions_permitted"),
            "passport_where": fact == "passport_kept_by_employer",
            "what_promised": True,
        }[variant]
        if not allowed:
            raise Rejected("that question does not fit this fact")
        self._add("open_questions", f"{fact}:{variant}",
                  _fill(text.QUESTIONS[variant], label=text.FACT_LABELS[fact]), [ref], by)

    def document(self, doc: object, ref: str | None = None, by: str = "agent") -> None:
        if not isinstance(doc, str) or doc not in text.DOCUMENTS:
            raise Rejected("unknown document")
        pair, ids = text.DOCUMENTS[doc], []
        if ref is not None:
            ref, fact, _ = self._target(ref)
            if self.category(fact) == "unverified":
                raise Rejected("a fact that could not be verified appears only as a question")
            if (doc == "payment_receipts" and fact not in ("recruitment_fees_paid_by", "deductions_permitted")) \
                    or (doc == "job_papers" and fact != "job_title"):
                raise Rejected("that document does not fit this fact")
            about = _fill(text.ABOUT, label=text.FACT_LABELS[fact])
            pair, ids = (pair[0] + about[0], pair[1] + about[1]), [ref]
        elif by == "agent":
            raise Rejected("a document request needs a ref")
        self._add("documents", doc, pair, ids, by)

    def summary(self, ref: str, by: str = "agent") -> None:
        ref, fact, index = self._target(ref)
        if sum(section == "summary" and key != "counts" for section, key in self.entries) >= MAX_SUMMARY:
            raise Rejected("the summary already has its three points")
        if index is None:
            if self.category(fact) not in CHANGE_CATEGORIES:
                raise Rejected("this fact is not a verified change")
            body = change_body(self.facts[fact], self.facts)
            pair = (text.RAISE_FIRST[0] + body[0], text.RAISE_FIRST[1] + body[1])
        else:
            pair = _fill(text.RAISE_WARNING, label=text.FACT_LABELS[fact])
        self._add("summary", ref, pair, [ref], by)

    # ---- the model's entry point ------------------------------------------

    def write_section(self, section: object, items: object, read: set[str] | None = None) -> dict:
        """Check each item on its own. Failed items are removed and counted.

        With `read`, an item must be about something the model has looked at.
        """
        writers = {
            "summary": lambda i: self.summary(i.get("ref")),
            "key_changes": lambda i: self.key_change(i.get("ref"), i.get("promise"), i.get("contract")),
            "warning_signs": lambda i: self.warning_sign(i.get("ref"), i.get("source_id"), i.get("quote")),
            "pattern": lambda i: self.pattern(i.get("ref"), i.get("cases")),
            "open_questions": lambda i: self.question(i.get("ref"), i.get("variant")),
            "documents": lambda i: self.document(i.get("document"), i.get("ref")),
        }
        if not isinstance(section, str) or section not in writers or not isinstance(items, list) \
                or len(items) > MAX_ITEMS:
            return {"accepted": 0, "rejected": []}
        accepted, rejected = 0, []
        for number, item in enumerate(items, 1):
            try:
                if not isinstance(item, dict):
                    raise Rejected("the item is not an object")
                if set(item) - ITEM_FIELDS:
                    raise Rejected("the item has a field that is not allowed")
                ref = item.get("ref")
                if read is not None and isinstance(ref, str) and ref not in read:
                    self._target(ref)  # a ref that does not exist is said to be just that
                    raise Rejected("read it before writing about it")
                writers[section](item)
                accepted += 1
            except Rejected as error:
                self.removed.append(f"{section}: {error}")
                rejected.append({"item": number, "reason": str(error)})
        return {"accepted": accepted, "rejected": rejected}

    # ---- the finished brief ------------------------------------------------

    def _complete(self) -> None:
        """Add, by code, everything a helper must not miss."""
        def add(section: str, key: str, write, *args) -> None:
            if (section, key) not in self.entries:
                write(*args, by="code")

        changes = [f for f in PRIORITY if self.category(f) in CHANGE_CATEGORIES]
        unverified = [f for f in PRIORITY if self.category(f) == "unverified"]
        for fact in changes:
            add("key_changes", fact, self.key_change, f"fact:{fact}")
            if self.same_change(fact):
                add("pattern", fact, self.pattern, f"fact:{fact}")
        for index in range(len(self.case["warnings"])):
            add("warning_signs", f"warning:{index + 1}", self.warning_sign, f"warning:{index + 1}")
        for fact in unverified:
            # Another question about the fact does not say it could not be verified.
            add("open_questions", f"{fact}:clearer_copy", self.question, f"fact:{fact}", "clearer_copy")
        for document in ("promise_original", "contract_clear_copy"):
            add("documents", document, self.document, document)
        counts = _fill(text.COUNTS, changes=str(len(changes)), warnings=str(len(self.case["warnings"])),
                       unverified=str(len(unverified)))
        self._add("summary", "counts", counts, [], "code")

    def build(self) -> Brief:
        self._complete()
        sections: dict[str, list[Sentence]] = {name: [] for name in text.SECTIONS}

        def rank(entry: tuple[tuple[str, str], Sentence]):
            (section, key), sentence = entry
            if section == "summary":
                return (0 if key == "counts" else 1, 0)
            fact = next((i[5:] for i in sentence["ids"] if i.startswith("fact:")), None)
            return (0, PRIORITY.index(fact) if fact in PRIORITY else -1)

        for (section, _), sentence in sorted(self.entries.items(), key=rank):
            sections[section].append(sentence)
        every = [s for rows in sections.values() for s in rows]
        by_agent = sum(s["by"] == "agent" for s in every)
        dated = _fill(text.CASE_DATE, case_id=self.case["id"], date=self.case["openedOn"])
        # Called invented only when this case and every case it is linked to are.
        invented = self.invented
        if invented is None:
            invented = all(c["invented"] for c in (self.case, *(other for _, other, _ in self.related)))
        label = tuple(f"{text.INVENTED[i]} " if invented else "" for i in range(2))
        return {
            "case_id": self.case["id"],
            "case_date": self.case["openedOn"],
            "invented": invented,
            "status": "draft",
            "approved_by": None,
            "notice_en": f"{label[0]}{dated[0]} {text.NOTICE[0]}",
            "notice_hi": f"{label[1]}{dated[1]} {text.NOTICE[1]}",
            "sections": sections,
            "stats": {
                "written": len(every), "by_agent": by_agent, "by_code": len(every) - by_agent,
                "removed": len(self.removed), "removed_reasons": list(self.removed),
            },
        }


def _as_plain(row: Sentence) -> Sentence:
    return {**row, "en": plain_text(row["en"]), "hi": plain_text(row["hi"])}


def check_output(brief: Brief, data: BriefInput, guard: Guard) -> Brief:
    """The last look before a brief is returned.

    Every value, source and reference is checked again against the stored case: code
    writes the whole brief again from a fresh copy and a sentence stays only if it
    matches. More than a few failures and only the freshly written brief is returned.
    """
    fresh = Builder(copy.deepcopy(data))
    fresh._complete()
    bad = 0
    for name, rows in brief["sections"].items():
        kept = []
        for row in rows:
            if _holds(row, fresh):
                kept.append(_as_plain(row))
            else:
                bad += 1
                guard.refuse("output_item", 15)
        brief["sections"][name] = kept
    if bad:
        if bad > MAX_BAD_OUTPUT:
            written = Builder(data).build()["sections"]
            brief["sections"] = {name: [_as_plain(row) for row in rows] for name, rows in written.items()}
        stats = brief["stats"]
        every = [s for rows in brief["sections"].values() for s in rows]
        stats["written"], stats["by_agent"] = len(every), sum(s["by"] == "agent" for s in every)
        stats["by_code"] = stats["written"] - stats["by_agent"]
        stats["removed"] += bad
        stats["removed_reasons"] += ["a sentence did not match the stored case"] * bad
        brief["run"]["guard"] = guard.record()
    brief["status"], brief["approved_by"] = "draft", None  # only a person approves
    return brief


def _holds(row: Sentence, fresh: Builder) -> bool:
    """Whether code, asked again, writes exactly this sentence from the stored case."""
    section, ids = row["section"], row["ids"]
    for (where, _), sentence in fresh.entries.items():
        if where == section and (sentence["en"], sentence["hi"], sentence["ids"]) == (row["en"], row["hi"], ids):
            return True
    ref = ids[1] if len(ids) > 1 else None
    if ref is None:
        return False
    # Every way the model may have asked for this sentence, each tried on an empty builder.
    if section == "summary":
        ways = [lambda b: b.summary(ref)]
    elif section == "open_questions":
        ways = [lambda b, v=variant: b.question(ref, v) for variant in text.QUESTIONS]
    elif section == "documents":
        ways = [lambda b, d=document: b.document(d, ref) for document in text.DOCUMENTS]
    elif section == "warning_signs":
        ways = [lambda b, k=key, q=p["quote"]: b.warning_sign(ref, k, q) for key, p in fresh.passages.items()]
    else:
        return False
    for way in ways:
        again = Builder({"case": fresh.case, "matches": [other for _, other, _ in fresh.related]})
        try:
            way(again)
        except Rejected:
            continue
        if any((s["en"], s["hi"], s["ids"]) == (row["en"], row["hi"], ids) for s in again.entries.values()):
            return True
    return False


def approve(brief: Brief, approved_by: str) -> Brief:
    """A person's approval, after any edits. This is never a tool of the agent."""
    if not isinstance(approved_by, str) or not approved_by.strip():
        raise ValueError("approval needs the name of the person approving")
    approved = copy.deepcopy(brief)
    approved["status"], approved["approved_by"] = "approved", approved_by.strip()
    return approved


def as_text(brief: Brief, language: Literal["en", "hi"]) -> str:
    """Plain text of a brief for a person to read and edit."""
    index = 0 if language == "en" else 1
    lines = [brief[f"notice_{language}"], ""]
    for name, rows in brief["sections"].items():
        if rows:
            lines.append(text.SECTIONS[name][index])
            lines += [f"- {row[language]} [{', '.join(row['ids'])}]" for row in rows]
            lines.append("")
    return "\n".join(lines)
