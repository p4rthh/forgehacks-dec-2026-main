"""What the worker can do next about a fact that ends "Cannot verify".

Code decides it from what each reader did: whether it found the term, whether its
reading passed the checks, and the page it gave. No model is needed. The planner
may only pick between the actions `options` returns for a fact.

Every sentence comes from the tables below. The only things put into one are a
fact's label and question, the document's name and a page number that code checked,
so no text from a document or a model can reach a sentence.

A page number is the page's place in what was sent, which is often not the number
printed on it, so the sentence says which count it means.

Every page the agent sees has already passed the photo check, so there is no
wording about blur, glare or a line on the page: nothing here could show it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agent import config
from agent.rules import Checks, Observation
from reader.schema import FACT_NAMES, RawFactExtraction

ACTIONS = ("retake_page", "check_page", "ask_question", "check_document")
PAGE_ACTIONS = ("retake_page", "check_page")
# What happens in practice matters for these whatever the page says, so asking comes first.
CONDUCT = ("recruitment_fees_paid_by", "passport_kept_by_employer", "deductions_permitted")

# fact: (label, label in Hindi, question, question in Hindi). Labels match web/src/copy.ts in meaning.
FACTS: dict[str, tuple[str, str, str, str]] = {
    "basic_pay": (
        "basic pay", "मूल वेतन",  # REVIEW
        "What is my basic pay each month, and in which currency?",
        "मेरा हर महीने का मूल वेतन कितना है, और किस मुद्रा में?",  # REVIEW
    ),
    "allowances": (
        "allowances", "भत्ते",  # REVIEW
        "Will I get any allowances, such as housing, food or transport? If so, how much is each?",
        "क्या मुझे कोई भत्ते मिलेंगे, जैसे रहने, खाने या आने-जाने के? अगर हाँ, तो हर एक कितना है?",  # REVIEW
    ),
    "total_pay": (
        "total pay", "कुल वेतन",  # REVIEW
        "What is my total pay each month with everything included, and in which currency?",
        "सब कुछ मिलाकर मेरा हर महीने का कुल वेतन कितना है, और किस मुद्रा में?",  # REVIEW
    ),
    "daily_hours": (
        "hours of work a day", "रोज़ के काम के घंटे",  # REVIEW
        "How many hours will I work each day, and on how many days each week?",
        "मुझे रोज़ कितने घंटे और हफ़्ते में कितने दिन काम करना होगा?",  # REVIEW
    ),
    "days_off": (
        "days off", "छुट्टी के दिन",  # REVIEW
        "How many days off will I get each week, and are they paid?",
        "मुझे हर हफ़्ते कितने दिन की छुट्टी मिलेगी, और क्या उन दिनों का वेतन मिलेगा?",  # REVIEW
    ),
    "job_title": (
        "job", "काम",  # REVIEW
        "What is my job, and what job title will the contract give it?",
        "मेरा काम क्या होगा, और अनुबंध में उसका कौन-सा पद लिखा जाएगा?",  # REVIEW
    ),
    "contract_length_months": (
        "contract length", "अनुबंध की अवधि",  # REVIEW
        "For how many months or years is the contract?",
        "यह अनुबंध कितने महीने या कितने साल का है?",  # REVIEW
    ),
    "probation_days": (
        "probation period", "परीक्षण अवधि",  # REVIEW
        "Is there a probation period? If so, how long is it, and what happens to my pay and my job during it?",
        "क्या कोई परीक्षण अवधि है? अगर हाँ, तो वह कितनी लंबी है, और उस दौरान मेरे वेतन और नौकरी का क्या होगा?",  # REVIEW
    ),
    "recruitment_fees_paid_by": (
        "who pays recruitment fees", "भर्ती की फ़ीस कौन देगा",  # REVIEW
        "Are there any recruitment fees? Who pays them, and will I have to pay anything?",
        "क्या भर्ती की कोई फ़ीस है? वह कौन देगा, और क्या मुझे कुछ भी देना होगा?",  # REVIEW
    ),
    "passport_kept_by_employer": (
        "who keeps your passport", "पासपोर्ट किसके पास रहेगा",  # REVIEW
        "Who will keep my passport once I am there?",
        "वहाँ पहुँचने के बाद मेरा पासपोर्ट किसके पास रहेगा?",  # REVIEW
    ),
    "deductions_permitted": (
        "pay deductions", "वेतन से कटौती",  # REVIEW
        "Will any money be taken out of my pay? If so, what for, and how much?",
        "क्या मेरे वेतन से कोई पैसा काटा जाएगा? अगर हाँ, तो किस लिए और कितना?",  # REVIEW
    ),
}

# In Hindi each name is in the form it takes before "में", "के" or "को".
DOCUMENTS: dict[str, tuple[str, str]] = {
    "contract": ("contract", "अनुबंध"),  # REVIEW
    "promise": ("job promise", "नौकरी के वादे"),  # REVIEW
}

SENTENCES: dict[str, tuple[str, str]] = {
    "retake_page": (
        "We could not confirm “{label}” from page {page} of the {document}, counting from the first "
        "page you sent. Send a new, closer photo or scan of that page.",
        "{document} के पेज {page} से “{label}” की पुष्टि नहीं हो सकी (पन्ने आपके भेजे पहले पन्ने से गिनें)। "  # REVIEW
        "उसी पेज की पास से ली गई नई फ़ोटो या स्कैन भेजें।",  # REVIEW
    ),
    "check_page": (
        "We could not confirm “{label}”. Check it yourself on page {page} of the {document}, counting "
        "from the first page you sent, or ask someone you trust to read it with you.",
        "“{label}” की पुष्टि नहीं हो सकी। {document} के पेज {page} पर इसे खुद जाँचें "  # REVIEW
        "(पन्ने आपके भेजे पहले पन्ने से गिनें), या किसी भरोसेमंद व्यक्ति से कहें कि वे आपके साथ इसे पढ़ें।",  # REVIEW
    ),
    "ask_question": (
        "We could not confirm “{label}” in the {document}. Ask the recruiter or employer: "
        "“{question}” Ask for the answer in writing.",
        "{document} में “{label}” की पुष्टि नहीं हो सकी। भर्ती एजेंट या नियोक्ता से पूछें: "  # REVIEW
        "“{question}” लिखित जवाब माँगें।",  # REVIEW
    ),
    "check_document": (
        "We could not confirm “{label}”. Check the {document} yourself, "
        "or ask someone you trust to read it with you.",
        "“{label}” की पुष्टि नहीं हो सकी। {document} को खुद जाँचें, "  # REVIEW
        "या किसी भरोसेमंद व्यक्ति से कहें कि वे आपके साथ इसे पढ़ें।",  # REVIEW
    ),
}


# A term both papers were read for that code still could not compare: units that do not
# convert, or a total it could not work out.
NOT_COMPARED = (
    "We could not compare “{label}” between the job promise and the contract. Ask the recruiter or "
    "employer: “{question}” Ask for the answer in writing.",
    "नौकरी के वादे और अनुबंध के बीच “{label}” की तुलना नहीं हो सकी। भर्ती एजेंट या नियोक्ता से पूछें: "  # REVIEW
    "“{question}” लिखित जवाब माँगें।",  # REVIEW
)

# The recruiter's name and licence are shown as read and never judged.
RECRUITER: dict[str, tuple[str, str]] = {
    "recruiting_agent_name": (
        "We could not confirm the recruiter’s name in the {document}. Ask the recruiter for the full "
        "name of their agency, in writing.",
        "{document} में भर्ती एजेंट के नाम की पुष्टि नहीं हो सकी। भर्ती एजेंट से कहें कि वे अपनी एजेंसी का "  # REVIEW
        "पूरा नाम लिखकर दें।",  # REVIEW
    ),
    "recruiting_agent_license": (
        "We could not confirm the recruiter’s licence number in the {document}. Ask the recruiter for "
        "the licence number and which authority issued it, in writing.",
        "{document} में भर्ती एजेंट के लाइसेंस नंबर की पुष्टि नहीं हो सकी। भर्ती एजेंट से कहें कि वे लाइसेंस "  # REVIEW
        "नंबर और उसे जारी करने वाले विभाग का नाम लिखकर दें।",  # REVIEW
    ),
}


@dataclass(frozen=True)
class Seen:
    """One reading, reduced to what code worked out about it. It holds no document text."""

    slot: str
    company: str | None
    view: str
    found: str  # "supported", "unsure", "unsupported" or "nothing"
    page: int | None


def seen(observations: list[Observation], checks: Checks) -> list[Seen]:
    result = []
    for item in observations:
        raw = item.raw
        empty = not (raw.source_text or "").strip() and raw.value is None and raw.page is None
        if raw.status == "not_stated" or (raw.status == "cannot_verify" and empty):
            found = "nothing"
        elif checks.passes(raw):
            found = "supported"
        else:
            # "unsure": the reader itself said it could not read what it found.
            found = "unsure" if raw.status == "cannot_verify" else "unsupported"
        page = raw.page
        if not (isinstance(page, int) and not isinstance(page, bool) and 1 <= page <= checks.page_count):
            page = None
        result.append(Seen(item.slot, item.company, item.view, found, page))
    return result


def evidenced_page(readings: list[Seen], page_count: int) -> int | None:
    """The one page to name, or None when nothing shows which it is."""
    found = [item for item in readings if item.found != "nothing"]
    if not found:
        return None
    if page_count == 1:
        return 1
    pages = {item.page for item in found if item.page is not None}
    if len(pages) != 1:
        return None
    page = pages.pop()
    here = [item for item in found if item.page == page]
    # A section's page is set by code. A whole-page reader only says which page it was.
    if any(item.view == "crop" for item in here) or len({item.company for item in here} - {None}) >= 2:
        return page
    return None


def options(fact: str, readings: list[Seen], page_count: int, has_photo: bool) -> list[tuple[str, int | None]]:
    """The actions that fit this fact, each with its page. The first is the default."""
    if not readings:
        # What the readers did is unknown, so only the general step is certain to fit.
        return [("check_document", None), ("ask_question", None)]
    page = evidenced_page(readings, page_count) if has_photo else None
    found = {item.found for item in readings} - {"nothing"}
    if "supported" in found and page is not None:
        choices = [("check_page", page), ("ask_question", None)]
        return choices[::-1] if fact in CONDUCT else choices
    if "supported" not in found and page is not None:
        choices = [("ask_question", None), ("retake_page", page)]
        return choices[::-1] if "unsure" in found else choices
    return [("ask_question", None), ("check_document", None)]


def step(document: str, fact: str, action: str, page: int | None) -> dict[str, Any]:
    """The one place a sentence is built."""
    label, label_hi, question, question_hi = FACTS[fact]
    name, name_hi = DOCUMENTS[document]
    page = page if action in PAGE_ACTIONS else None
    english, hindi = SENTENCES[action]
    return {
        "document": document, "fact": fact, "action": action, "page": page,
        "en": english.format(label=label, document=name, question=question, page=page),
        "hi": hindi.format(label=label_hi, document=name_hi, question=question_hi, page=page),
    }


def complete(steps: list[dict[str, Any]], result: dict[str, Any]) -> list[dict[str, Any]]:
    """`steps` and one for everything the finished comparison still leaves open without one."""
    more = []
    covered = {item["fact"] for item in steps}
    for row in result["facts"]:
        name = row["fact"]
        if row["status"] == "cannot_verify" and name in FACT_NAMES and name not in covered:
            label, label_hi, question, question_hi = FACTS[name]
            english, hindi = NOT_COMPARED
            more.append({
                "document": "contract", "fact": name, "action": "ask_question", "page": None,
                "en": english.format(label=label, question=question),
                "hi": hindi.format(label=label_hi, question=question_hi),
            })
    for name, (english, hindi) in RECRUITER.items():
        pair = (result.get("recruiter_facts") or {}).get(name) or {}
        for document, (word, word_hi) in DOCUMENTS.items():
            if (pair.get(document) or {}).get("status") == "cannot_verify":
                more.append({
                    "document": document, "fact": name, "action": "ask_question", "page": None,
                    "en": english.format(document=word), "hi": hindi.format(document=word_hi),
                })
    return [*steps, *more]


def checks_for(source: Any) -> Checks:
    """How this document's readings are verified."""
    return Checks(
        promise_mode=source.kind == "promise",
        corpus=None if source.contents is not None else source.text,
        page_count=int(source.reading.get("page_count") or 1),
    )


def observations_of(source: Any, fact: str) -> list[Observation]:
    """What the two first readings said, when they were recorded."""
    if not all(mode in source.raw for mode in ("direct_original", "via_english")):
        return []
    return [
        Observation(
            slot, config.company_of(str(source.reading.get(key) or "").partition(":")[2]), "page",
            source.raw[mode].get(fact) or RawFactExtraction(fact=fact, status="not_stated"),
        )
        for slot, mode, key in (("first", "direct_original", "model_a"), ("second", "via_english", "model_b"))
    ]


def build(
    documents: list[Any], readings: list[dict[str, Any]],
    looked: dict[tuple[str, str], tuple[list[Observation], str | None]] | None = None,
) -> list[dict[str, Any]]:
    """One next step for every fact of `readings` still "Cannot verify".

    `looked` holds, per (document, fact), everything the agent's readers said and
    the action the planner picked. A pick that does not fit is ignored.
    """
    result = []
    for source, reading in zip(documents, readings):
        quality = reading.get("quality")
        if not isinstance(quality, dict) or quality.get("needs_retake"):
            continue  # the check has already asked for a new photo of the whole document
        checks = checks_for(source)
        has_photo = source.contents is not None
        for row in reading["facts"]:
            name = row["fact"]
            if row["status"] != "cannot_verify" or name not in FACT_NAMES:
                continue
            observations, picked = (looked or {}).get((source.kind, name)) or (observations_of(source, name), None)
            choices = options(name, seen(observations, checks), checks.page_count, has_photo)
            action, page = next((choice for choice in choices if choice[0] == picked), choices[0])
            result.append(step(source.kind, name, action, page))
    return result
