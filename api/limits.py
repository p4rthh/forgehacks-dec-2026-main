"""Limits that protect provider credits and memory when the check service is on a public link.

Counts live in this process's memory: they start again when the service restarts,
and two instances count separately. Run one instance.
"""

from collections import deque
from dataclasses import dataclass
from datetime import date, datetime, timezone
from ipaddress import ip_address, ip_network
import re
from threading import Condition, Lock
from time import monotonic
from typing import Callable, Mapping

VISITOR_WINDOW_SECONDS = 600
DEFAULT_VISITOR_REQUESTS = 60
DEFAULT_CONCURRENT_CHECKS = 4
# A check makes two Gemini calls, each retried up to twice, three times after a quick 503: 500 free requests
# a day are sure to cover 62 checks, and 125 only while the two calls need no more than two retries between them.
DEFAULT_DAILY_LIVE_CHECKS = 125
# Model-written case briefs have their own, so pressing an example again and again cannot use up checks.
DEFAULT_DAILY_LIVE_BRIEFS = 25
DEFAULT_UPLOAD_MB = 80
# One request can be a little over 20 MiB, so a smaller budget could never take it.
MIN_UPLOAD_MB = 21
MAX_TRACKED_VISITORS = 10_000
# Gemini's free tier takes this many requests a minute for gemini-3.5-flash-lite; a check makes two.
DEFAULT_GEMINI_PER_MINUTE = 15
GEMINI_CALLS_PER_CHECK = 2
# How long a check may wait for them. With two readings of up to 45 s each it still ends inside
# 145 s; with the backup readers on there is no time to spare, so a check does not wait.
GEMINI_WAIT_SECONDS = 20.0


def visitor_key(peer: str, header_values: list[str]) -> str:
    """The address to count a request against.

    header_values holds what arrived in the one trusted proxy header, and is empty
    when no header is trusted. A proxy adds its own entry last, so only the last
    one is read: anything before it may have been typed by the sender.
    """
    candidates = [header_values[-1].rsplit(",", 1)[-1].strip()] if header_values else []
    for text in (*candidates, peer):
        try:
            address = ip_address(text)
        except ValueError:
            continue
        if address.version == 4:
            return str(address)
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        # One connection usually owns a whole /64, so count the /64.
        return str(ip_network((int(address) >> 64 << 64, 64)))
    return peer


class VisitorLimit:
    """At most `limit` requests from one address in any `window` seconds."""

    def __init__(
        self, limit: int, window: float = VISITOR_WINDOW_SECONDS, *,
        clock: Callable[[], float] = monotonic, max_visitors: int = MAX_TRACKED_VISITORS,
    ) -> None:
        self.limit = limit
        self.window = window
        self.clock = clock
        self.max_visitors = max_visitors
        self._seen: dict[str, deque[float]] = {}
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        with self._lock:
            now = self.clock()
            times = self._seen.get(key)
            if times is None:
                if len(self._seen) >= self.max_visitors:
                    self._make_room(now)
                times = self._seen[key] = deque()
            while times and now - times[0] >= self.window:
                times.popleft()
            if len(times) >= self.limit:
                return False
            times.append(now)
            return True

    def _make_room(self, now: float) -> None:
        for key in [key for key, times in self._seen.items() if now - times[-1] >= self.window]:
            del self._seen[key]
        if len(self._seen) >= self.max_visitors:
            for key in list(self._seen)[:max(1, self.max_visitors // 10)]:
                del self._seen[key]


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


class DailyCap:
    """At most `limit` live checks in one UTC day."""

    def __init__(self, limit: int, *, today: Callable[[], date] = _utc_today) -> None:
        self.limit = limit
        self.today = today
        self._day: date | None = None
        self._used = 0
        self._lock = Lock()

    def take(self) -> bool:
        with self._lock:
            day = self.today()
            if day != self._day:
                self._day, self._used = day, 0
            if self._used >= self.limit:
                return False
            self._used += 1
            return True


class UploadBudget:
    """At most `total` upload bytes held at once, and at most `per_visitor` of them for one address."""

    def __init__(self, total: int, per_visitor: int) -> None:
        self.total = total
        self.per_visitor = per_visitor
        self.used = 0
        self._held: dict[str, int] = {}
        self._lock = Lock()

    def take(self, key: str, size: int) -> bool:
        with self._lock:
            held = self._held.get(key, 0)
            if self.used + size > self.total or held + size > self.per_visitor:
                return False
            self.used += size
            self._held[key] = held + size
            return True

    def give(self, key: str, size: int) -> None:
        with self._lock:
            self.used -= size
            left = self._held.get(key, 0) - size
            if left > 0:
                self._held[key] = left
            else:
                self._held.pop(key, None)


class MinuteBudget:
    """At most `limit` model calls in any `window` seconds, shared by every check.

    A check holds places before anything is read, so it is not turned away half way
    through, and each is counted from the moment its call is made.
    """

    def __init__(self, limit: int, window: float = 60.0, *, clock: Callable[[], float] = monotonic) -> None:
        self.limit = limit
        self.window = window
        self.clock = clock
        self._made: deque[float] = deque()
        self._held = 0
        self._changed = Condition()

    def _free(self, now: float) -> int:
        while self._made and now - self._made[0] >= self.window:
            self._made.popleft()
        return self.limit - len(self._made) - self._held

    def hold(self, calls: int, wait: float = 0.0) -> "Places | None":
        """Places for this many calls, waiting up to `wait` seconds. None when there will be none."""
        until = self.clock() + wait
        with self._changed:
            while True:
                now = self.clock()
                short = calls - self._free(now)
                if short <= 0:
                    self._held += calls
                    return Places(self, calls)
                # When enough of the calls made will have left the window, if that alone can do it.
                due = self._made[short - 1] + self.window if short <= len(self._made) else None
                # Held places may be given back sooner than any call made leaves the window.
                if now >= until or (due is not None and due > until and not self._held):
                    return None
                self._changed.wait(min(until, due if due is not None and due <= until else until) - now)


class Places:
    """What one check holds of a MinuteBudget."""

    def __init__(self, budget: MinuteBudget, calls: int) -> None:
        self.budget = budget
        self.left = calls

    def take(self, retry: bool = False) -> bool:
        """Count one call as it is made.

        A first call uses a place held for it. A retry never does, or the contract's place would be
        gone: it needs a free one, and False says the minute has none.
        """
        budget = self.budget
        with budget._changed:
            now = budget.clock()
            free = budget._free(now)
            if retry:
                if free <= 0:
                    return False
            elif self.left:
                self.left -= 1
                budget._held -= 1
            budget._made.append(now)
            return True

    def release(self) -> None:
        """Give back the places no call was made in."""
        with self.budget._changed:
            self.budget._held -= self.left
            self.left = 0
            self.budget._changed.notify_all()


@dataclass(frozen=True)
class Limits:
    """What the server enforces. The bare default caps the checks and upload bytes held at once."""

    visitors: VisitorLimit | None = None
    daily: DailyCap | None = None
    briefs: DailyCap | None = None
    concurrent_checks: int = DEFAULT_CONCURRENT_CHECKS
    client_ip_header: str | None = None
    upload_bytes: int = DEFAULT_UPLOAD_MB * 1024 * 1024
    gemini: MinuteBudget | None = None


def limits_from_env(environ: Mapping[str, str]) -> Limits:
    def number(name: str, default: int, *, lowest: int) -> int:
        text = environ.get(name, "").strip()
        if not text:
            return default
        if not re.fullmatch(r"[0-9]{1,6}", text) or int(text) < lowest:
            raise ValueError(f"{name} must be a whole number from {lowest} to 999999")
        return int(text)

    header = environ.get("SAMEDEAL_CLIENT_IP_HEADER", "").strip()
    if header and not re.fullmatch(r"[A-Za-z0-9-]{1,64}", header):
        raise ValueError("SAMEDEAL_CLIENT_IP_HEADER must be one header name")
    return Limits(
        visitors=VisitorLimit(number("SAMEDEAL_VISITOR_LIMIT", DEFAULT_VISITOR_REQUESTS, lowest=1)),
        daily=DailyCap(number("SAMEDEAL_DAILY_LIVE_LIMIT", DEFAULT_DAILY_LIVE_CHECKS, lowest=0)),
        briefs=DailyCap(number("SAMEDEAL_DAILY_BRIEF_LIMIT", DEFAULT_DAILY_LIVE_BRIEFS, lowest=0)),
        concurrent_checks=number("SAMEDEAL_MAX_CHECKS", DEFAULT_CONCURRENT_CHECKS, lowest=1),
        client_ip_header=header or None,
        upload_bytes=number("SAMEDEAL_MAX_UPLOAD_MB", DEFAULT_UPLOAD_MB, lowest=MIN_UPLOAD_MB) * 1024 * 1024,
        gemini=MinuteBudget(
            number("SAMEDEAL_GEMINI_PER_MINUTE", DEFAULT_GEMINI_PER_MINUTE, lowest=GEMINI_CALLS_PER_CHECK),
        ),
    )
