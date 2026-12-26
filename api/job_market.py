"""Kariaa's advertised pay for a job and place, and other open jobs like it.

Only a job title and a place are sent to Kariaa. The worker's pay is compared
here, in plain code, and only against listings that visibly name the same job.
Advertised pay is not a wage rule; the wage rules live in ``engine/`` and are
never mixed with these figures.
"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from http import HTTPStatus
import json
import math
import os
import re
from threading import Lock
from time import monotonic
from typing import Callable
from urllib.parse import urlsplit

# The Kariaa protocol code belongs to the message check; there is no second copy.
from api.scam_check import (
    KARIAA_TIMEOUT_SECONDS, MAX_KARIAA_TEXT, MIN_KARIAA_TEXT, _MISSING_INFORMATION,
    UpstreamUnavailable, _json_rpc, check_kariaa,
)
from engine.compare import normalized_job_title

JOB_MARKET_PATH = "/api/job-market"
MAX_REQUEST_BYTES = 4 * 1024
SEARCH_TIMEOUT_SECONDS = 25
TIMEOUT_SECONDS = 45
MAX_KARIAA_CALLS = 4
MAX_JOBS = 5
SEARCH_LIMIT = 20
MIN_LISTINGS = 3
CACHE_SECONDS = 600
CACHE_ENTRIES = 128

_FIELDS = frozenset({"job_title", "country", "city", "monthly_pay", "currency", "consent"})

# code -> (name sent to Kariaa, spellings accepted in input and in listing places)
_COUNTRIES: dict[str, tuple[str, frozenset[str]]] = {
    "IN": ("India", frozenset({"in", "india"})),
    "SA": ("Saudi Arabia", frozenset({"sa", "ksa", "saudi arabia", "kingdom of saudi arabia"})),
    "AE": ("United Arab Emirates", frozenset({"ae", "uae", "united arab emirates"})),
    "QA": ("Qatar", frozenset({"qa", "qatar"})),
    "KW": ("Kuwait", frozenset({"kw", "kuwait"})),
    "OM": ("Oman", frozenset({"om", "oman"})),
    "BH": ("Bahrain", frozenset({"bh", "bahrain"})),
}

# A title carrying one of these is a different job unless the worker's title has it too.
_RANK_WORDS = frozenset({
    "apprentice", "assistant", "chief", "coordinator", "deputy", "director", "executive",
    "foreman", "head", "helper", "instructor", "intern", "lead", "leader", "manager",
    "superintendent", "supervisor", "trainee", "trainer",
})
# The words that may directly follow the job title and leave it the same job.
_AFTER_TITLE = frozenset({
    "at", "for", "grade", "i", "ii", "iii", "in", "job", "needed", "required", "staff",
    "urgent", "urgently", "vacancy", "wanted", "with", "worker",
})

# Hindi is marked REVIEW until a person has checked it.
_NOTICES: dict[str, tuple[str, str]] = {
    "sent": (
        "Only the job title and place were sent to Kariaa. Your pay, names and documents were not sent.",
        "Kariaa को केवल काम का नाम और जगह भेजी गई। आपका वेतन, नाम और दस्तावेज़ नहीं भेजे गए।",  # REVIEW
    ),
    "nothing_sent": (
        "Nothing was sent to Kariaa.",
        "Kariaa को कुछ नहीं भेजा गया।",  # REVIEW
    ),
    "consent_needed": (
        "To check advertised pay and similar jobs, first agree to send the job title and place to Kariaa.",
        "विज्ञापित वेतन और ऐसी ही नौकरियाँ देखने के लिए, पहले काम का नाम और जगह Kariaa को भेजने की सहमति दें।",  # REVIEW
    ),
    "advertised_pay": (
        "These figures are what employers advertise in job listings. They are not a minimum that anyone has to pay.",
        "ये आँकड़े वही हैं जो नियोक्ता नौकरी के विज्ञापनों में लिखते हैं। यह कोई ऐसी न्यूनतम रकम नहीं है जो देना ज़रूरी हो।",  # REVIEW
    ),
    "jobs_not_checked": (
        "These jobs were found online, not checked by us.",
        "ये नौकरियाँ ऑनलाइन मिली हैं, हमने इनकी जाँच नहीं की है।",  # REVIEW
    ),
    "no_signs_is_not_proof": (
        "If no warning signs are listed, that does not tell you the job is genuine.",
        "कोई चेतावनी का संकेत न दिखने का मतलब यह नहीं कि नौकरी असली है।",  # REVIEW
    ),
}


class JobMarketInputError(Exception):
    def __init__(self, code: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class Query:
    job_title: str | None  # None when there is no English title to search with
    country: str
    city: str | None
    monthly_pay: float | None
    currency: str | None
    consent: bool = False

    @property
    def location(self) -> str:
        name = _COUNTRIES[self.country][0]
        return f"{self.city}, {name}" if self.city else name


def _english_title(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise JobMarketInputError("invalid_job_title")
    title = value.replace("’", "'").replace("–", "-").strip()
    # Hindi or Arabic wording is not translated here; only the reader's English title is used.
    if not title or any(char.isalpha() and not char.isascii() for char in title):
        return None
    # The title leaves this machine, so refuse anything shaped like a contact, an ID or a sentence.
    if (
        len(title) > 60 or len(title.split()) > 8
        or not re.fullmatch(r"[A-Za-z0-9 .,&()'/+-]+", title) or not re.search(r"[A-Za-z]", title)
        or sum(char.isdigit() for char in title) > 2 or "www." in title.lower()
    ):
        raise JobMarketInputError("invalid_job_title")
    return " ".join(title.split())


def parse_request(body: bytes, content_type: str) -> Query:
    if content_type.split(";")[0].strip().lower() != "application/json":
        raise JobMarketInputError("unsupported_media_type", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
    if len(body) > MAX_REQUEST_BYTES:
        raise JobMarketInputError("payload_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise JobMarketInputError("invalid_json") from None
    if not isinstance(data, dict):
        raise JobMarketInputError("invalid_json")
    # An unknown field is refused so that a name or employer is never accepted by mistake.
    if set(data) - _FIELDS:
        raise JobMarketInputError("unexpected_field")

    wanted = data.get("country")
    wanted = wanted.strip().casefold() if isinstance(wanted, str) else ""
    country = next((code for code, (_, names) in _COUNTRIES.items() if wanted in names), None)
    if country is None:
        raise JobMarketInputError("unsupported_country")

    city = data.get("city")
    if city is not None:
        if not isinstance(city, str) or (city.strip() and not re.fullmatch(r"[A-Za-z .'-]{2,60}", city.strip())):
            raise JobMarketInputError("invalid_city")
        city = " ".join(city.split()) or None

    pay = data.get("monthly_pay")
    if pay is not None:
        if isinstance(pay, bool) or not isinstance(pay, (int, float)) or not 0 < pay <= 1e9:
            raise JobMarketInputError("invalid_pay")
    currency = data.get("currency")
    if currency is not None:
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Za-z]{3}", currency.strip()):
            raise JobMarketInputError("invalid_currency")
        currency = currency.strip().upper()
    if pay is not None and currency is None:
        raise JobMarketInputError("invalid_currency")
    return Query(_english_title(data.get("job_title")), country, city, pay, currency, data.get("consent") is True)


def _words(text: str) -> list[str]:
    normalized = normalized_job_title({"value": text}) or ""  # type: ignore[typeddict-item]
    normalized = re.sub(r"\blabou?rers?\b", "worker", normalized)
    return re.findall(r"[a-z0-9]+", normalized)


def _segments(title: str) -> list[list[str]]:
    title = re.sub(r"(?i)\ba\s*/\s*c\b", "AC", title)
    return [_words(part) for part in re.split(r"[|/,()\[\]:;&+·•]|\s[-–—]+|[-–—]+\s", title) if part.strip()]


def same_job(wanted: str, found: str) -> bool:
    """True only when a listing's title plainly names the worker's job.

    Deliberately strict: a real match may be dropped, but "Assistant Director of
    Housekeeping" must never stand in for a housekeeper.
    """
    role = [word for part in _segments(wanted) for word in part]
    parts = _segments(found)
    if not role or any(word in _RANK_WORDS and word not in role for part in parts for word in part):
        return False
    for part in [*parts, [word for piece in parts for word in piece]]:
        for start in range(len(part) - len(role) + 1):
            window = part[start:start + len(role)]
            if window[:-1] == role[:-1] and window[-1] in (role[-1], f"{role[-1]}s"):
                after = part[start + len(role):]
                if not after or after[0] in _AFTER_TITLE or after[0].isdigit():
                    return True
    return False


def _in_country(place: str, country: str, city: str | None) -> bool:
    tokens = [token.strip().casefold() for token in place.split(",") if token.strip()]
    if not tokens:
        return False
    if tokens[-1] in _COUNTRIES[country][1]:
        return True
    return city is not None and tokens == [city.casefold()]


def _text(value: object, limit: int = 200) -> str | None:
    if not isinstance(value, str):
        return None
    return " ".join(value.split())[:limit] or None


def _link(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 2000 or any(char.isspace() for char in value):
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.hostname or "@" in parsed.netloc:
        return None
    return value


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if 0 < value < math.inf else None


def _parse_estimate(data: dict) -> dict:
    postings = data.get("postings")
    if isinstance(postings, bool) or not isinstance(postings, int) or postings < 0:
        raise UpstreamUnavailable
    links: list[dict] = []
    examples = data.get("examples")
    for item in examples if isinstance(examples, list) else []:
        if not isinstance(item, dict):
            continue
        url, title = _link(item.get("url")), _text(item.get("title"))
        if url and title and all(url != link["url"] for link in links):
            links.append({
                "title": title, "company": _text(item.get("company")),
                "place": _text(item.get("location")), "pay": _text(item.get("pay")), "url": url,
            })
    return {
        "listings_found": postings, "links": links, "scope": _text(data.get("scope")),
        "currency": _text(data.get("currency"), 10), "period": _text(data.get("period"), 10),
        "low": _number(data.get("typical_low")), "high": _number(data.get("typical_high")),
    }


def compare_pay(query: Query, estimate: dict | None) -> dict:
    result = {
        "status": "could_not_check", "reason": None,
        "your_monthly_pay": query.monthly_pay, "your_currency": query.currency,
        "listings_found": None, "links": [], "range": None, "scope": None,
    }
    if estimate is None:
        return result
    result.update({key: estimate[key] for key in ("listings_found", "links", "scope")})

    def not_enough(reason: str) -> dict:
        result.update({"status": "not_enough_data", "reason": reason})
        return result

    if estimate["listings_found"] < MIN_LISTINGS:
        return not_enough("too_few_listings")
    if len(estimate["links"]) < MIN_LISTINGS:
        return not_enough("too_few_links")
    assert query.job_title is not None
    # Kariaa's range covers these listings; one unrelated job makes the range unusable.
    if not all(same_job(query.job_title, link["title"]) for link in estimate["links"]):
        return not_enough("different_jobs_in_listings")
    low, high, currency, period = (estimate[key] for key in ("low", "high", "currency", "period"))
    if low is None or high is None or low > high or currency is None or period is None:
        return result
    result["range"] = {"low": low, "high": high, "currency": currency, "period": period}
    if query.monthly_pay is None:
        return not_enough("no_pay_given")
    if period != "month":
        return not_enough("period_differs")
    if currency != query.currency:
        return not_enough("currency_differs")
    result["status"] = (
        "below_typical_range" if query.monthly_pay < low
        else "above_typical_range" if query.monthly_pay > high
        else "within_typical_range"
    )
    return result


def select_jobs(query: Query, results: list) -> tuple[list[dict], int]:
    """Return up to five matching jobs (with their Kariaa ids) and how many results did not match."""
    kept: list[dict] = []
    seen: set[str] = set()
    dropped = 0
    assert query.job_title is not None
    for item in results:
        item = item if isinstance(item, dict) else {}
        url, title, place = _link(item.get("url")), _text(item.get("title")), _text(item.get("location"))
        remote = place is not None and (
            place.casefold().startswith("remote") or str(item.get("work_type", "")).casefold() == "remote"
        )
        if (
            not url or not title or not place or url in seen or remote
            or not same_job(query.job_title, title) or not _in_country(place, query.country, query.city)
        ):
            dropped += 1
            continue
        seen.add(url)
        if len(kept) == MAX_JOBS:
            continue
        posted = str(item.get("posted") or "")[:10]
        try:
            date.fromisoformat(posted)
        except ValueError:
            posted = None
        kept.append({
            "job_id": _text(item.get("job_id"), 500), "title": title, "company": _text(item.get("company")),
            "place": place, "posted": posted, "url": url, "pay": _text(item.get("pay")),
        })
    return kept, dropped


def kariaa_tool(name: str, arguments: dict) -> dict:
    timeout = SEARCH_TIMEOUT_SECONDS if name == "search_jobs" else KARIAA_TIMEOUT_SECONDS
    response, _ = _json_rpc({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }, timeout=timeout)
    result = response.get("result")
    if (
        "error" in response
        or not isinstance(result, dict)
        or result.get("isError")
        or not isinstance(result.get("structuredContent"), dict)
    ):
        raise UpstreamUnavailable
    return result["structuredContent"]


class JobMarket:
    def __init__(
        self, call: Callable[[str, dict], dict] = kariaa_tool,
        check_post: Callable[[str], list] = check_kariaa, *,
        invented: bool = False, timeout: float = TIMEOUT_SECONDS, clock: Callable[[], float] = monotonic,
    ) -> None:
        self.call = call
        self.check_post = check_post
        self.invented = invented
        self.timeout = timeout
        self.clock = clock
        # One small pool for the whole service keeps the load on Kariaa gentle.
        self.pool = ThreadPoolExecutor(max_workers=MAX_KARIAA_CALLS, thread_name_prefix="kariaa")
        self._cache: dict[tuple[str, str], tuple[float, dict]] = {}
        self._lock = Lock()

    def close(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)

    def _wait(self, future: Future, deadline: float):
        """Return the call's result, or None when it failed or ran out of time."""
        try:
            return future.result(timeout=max(0.0, deadline - self.clock()))
        except Exception:  # any failure is "could not check", never an answer
            future.cancel()
            return None

    def _estimate(self, role: str, location: str) -> dict:
        return _parse_estimate(self.call("estimate_pay", {"role": role, "location": location}))

    def _search(self, role: str, location: str) -> dict:
        data = self.call("search_jobs", {"role": role, "location": location, "limit": SEARCH_LIMIT})
        if not isinstance(data.get("jobs"), list):
            raise UpstreamUnavailable
        return data

    def _check_listing(self, job_id: str | None) -> dict:
        not_checked = {"status": "not_checked", "signs": []}
        if not job_id:
            return not_checked
        data = self.call("get_job", {"job_id": job_id})
        description = data.get("description")
        if (
            not isinstance(description, str) or data.get("description_is_partial")
            or not MIN_KARIAA_TEXT <= len(description) <= MAX_KARIAA_TEXT
            # Kariaa's rules read English only.
            or sum(c.isalpha() and not c.isascii() for c in description) * 5 > sum(c.isalpha() for c in description)
        ):
            return not_checked
        signals = self.check_post(description)
        flat = " ".join(description.split()).casefold()
        warning_signals = [signal for signal in signals if signal.code not in _MISSING_INFORMATION]
        signs = [
            {"code": signal.code, "quote": signal.evidence}
            for signal in warning_signals
            if signal.evidence.strip() and " ".join(signal.evidence.split()).casefold() in flat
        ]
        if warning_signals and not signs:
            raise UpstreamUnavailable  # a sign we cannot quote is neither shown nor called clean
        return {"status": "signs_found" if signs else "no_signs_found", "signs": signs}

    def _fetch(self, query: Query) -> dict:
        assert query.job_title is not None
        key = (query.job_title.casefold(), query.location.casefold())
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached[0] > self.clock():
                return cached[1]

        deadline = self.clock() + self.timeout
        estimate_future = self.pool.submit(self._estimate, query.job_title, query.location)
        search_future = self.pool.submit(self._search, query.job_title, query.location)
        estimate = self._wait(estimate_future, deadline)
        search = self._wait(search_future, deadline)

        jobs: list[dict] = []
        dropped = None
        complete = estimate is not None and search is not None
        if search is not None:
            jobs, dropped = select_jobs(query, search["jobs"])
            checks = [self.pool.submit(self._check_listing, job.pop("job_id")) for job in jobs]
            for job, future in zip(jobs, checks):
                checked = self._wait(future, deadline)
                complete = complete and checked is not None
                job["post_check"] = checked or {"status": "could_not_check", "signs": []}

        more_pending = bool(search and search.get("more_pending"))
        data = {
            "estimate": estimate,
            "jobs": {
                "status": "could_not_check" if search is None else "found" if jobs else "none_found",
                "items": jobs, "dropped": dropped, "more_pending": more_pending,
            },
        }
        if complete and not more_pending:
            with self._lock:
                while len(self._cache) >= CACHE_ENTRIES:
                    del self._cache[next(iter(self._cache))]
                self._cache[key] = (self.clock() + CACHE_SECONDS, data)
        return data

    def lookup(self, body: bytes, content_type: str) -> dict:
        query = parse_request(body, content_type)
        if query.job_title is None:
            pay = compare_pay(query, None)
            pay.update({"status": "not_enough_data", "reason": "no_english_job_title"})
            sent, notices = None, ["nothing_sent"]
            jobs = {"status": "not_enough_data", "items": [], "dropped": None, "more_pending": False}
        elif not query.consent and not self.invented:
            pay = compare_pay(query, None)
            pay.update({"status": "not_enough_data", "reason": "consent_needed"})
            sent, notices = None, ["nothing_sent", "consent_needed"]
            jobs = {"status": "not_enough_data", "items": [], "dropped": None, "more_pending": False}
        else:
            data = self._fetch(query)
            pay, jobs = compare_pay(query, data["estimate"]), data["jobs"]
            sent = None if self.invented else {"role": query.job_title, "location": query.location}
            first_notice = "nothing_sent" if self.invented else "sent"
            notices = [first_notice, "advertised_pay", "jobs_not_checked", "no_signs_is_not_proof"]
        return {
            "invented": self.invented,
            "sent_to_kariaa": sent,
            "pay": pay,
            "jobs": jobs,
            "notices": [{"code": code, "en": _NOTICES[code][0], "hi": _NOTICES[code][1]} for code in notices],
        }


def _fixture_call(name: str, arguments: dict) -> dict:
    """Invented listings that go through the same parsing and matching as live ones."""
    if name == "get_job":
        return {"description": "Invented listing for the demo. No real employer is behind it."}
    role, location = arguments["role"], arguments["location"]
    listings = [
        {
            "job_id": f"invented-{number}", "title": role, "company": f"Invented Employer {number}",
            "location": location, "pay": f"AED {pay:,}/month", "posted": "2026-12-01",
            "url": f"https://example.com/invented-job-{number}",
        }
        for number, pay in enumerate((2500, 3000, 3500), start=1)
    ]
    if name == "search_jobs":
        return {"jobs": listings, "more_pending": False}
    return {
        "postings": len(listings), "typical_low": 2500, "typical_high": 3500,
        "currency": "AED", "period": "month", "scope": location, "examples": listings,
    }


def job_market_from_env() -> JobMarket:
    if "1" in (os.environ.get("SAMEDEAL_FAKE_JOB_MARKET"), os.environ.get("SAMEDEAL_FAKE_READERS")):
        return JobMarket(_fixture_call, lambda _text: [], invented=True)
    return JobMarket()
