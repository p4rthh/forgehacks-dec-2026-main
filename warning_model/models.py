"""Callers for the models compared here: prompt in, reply text out.

Every failure raises RuntimeError, so a rate limit or an outage is never counted
as an answer. Keys come from the environment through reader/env.py.
"""

from __future__ import annotations

import json
import threading
import time
from http.client import HTTPException
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from reader.adapters import DEFAULT_ADAPTION_BASE_URL
from reader.env import get_backend_api_key

TIMEOUT_SECONDS = 60
# Stops that the same request at temperature 0 would hit again.
FINAL_STOPS = {"length", "content_filter", "MAX_TOKENS", "SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST",
               "RECITATION", "SPII"}
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class Passing(RuntimeError):
    """A failure that may not happen again: an outage, a timeout, a cut-off reply."""


class RateLimited(Passing):
    """The provider asked us to wait; there is no answer."""


def _unfinished(finish: object) -> RuntimeError:
    kind = RuntimeError if finish in FINAL_STOPS else Passing
    return kind(f"reply not finished: {finish}")


def _post(url: str, body: dict, headers: dict[str, str]) -> dict:
    request = Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                      headers={"Content-Type": "application/json", **headers})
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read())
    except HTTPError as exc:
        if exc.code == 429:
            raise RateLimited("HTTP 429") from exc
        raise (Passing if exc.code >= 500 else RuntimeError)(f"HTTP {exc.code}") from exc
    except (URLError, OSError, HTTPException, ValueError) as exc:
        raise Passing(type(exc).__name__) from exc


def chat_completions(
    model: str, base_url: str = DEFAULT_ADAPTION_BASE_URL, api_key_env: str | None = "ADAPTION_API_KEY",
    temperature: float = 0,
) -> Callable[[str], str]:
    """An OpenAI-style endpoint: Adaption, or a local server running a downloaded model."""
    def call(prompt: str) -> str:
        headers = {}
        body = {"model": model, "temperature": temperature, "messages": [{"role": "user", "content": prompt}]}
        if api_key_env:
            headers["Authorization"] = f"Bearer {get_backend_api_key(api_key_env)}"
            body["reasoning_effort"] = "none"
        payload = _post(f"{base_url.rstrip('/')}/chat/completions", body, headers)
        try:
            choice = payload["choices"][0]
            answer, finish = choice["message"]["content"], choice.get("finish_reason")
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise Passing("no answer in response") from exc
        if finish != "stop":
            raise _unfinished(finish)
        if not isinstance(answer, str) or not answer.strip():
            raise Passing("empty answer")
        return answer
    return call


def gemini(model: str) -> Callable[[str], str]:
    def call(prompt: str) -> str:
        payload = _post(
            GEMINI_URL.format(model=model),
            {"contents": [{"parts": [{"text": prompt}]}],
             "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}},
            {"x-goog-api-key": get_backend_api_key("GEMINI_API_KEY")},
        )
        blocked = (payload.get("promptFeedback") or {}).get("blockReason")
        if blocked:
            raise RuntimeError(f"request blocked: {blocked}")
        try:
            candidate = payload["candidates"][0]
            finish = candidate.get("finishReason")
            if finish in FINAL_STOPS:
                raise _unfinished(finish)
            parts = candidate["content"]["parts"]
            answer = "".join(part.get("text", "") for part in parts if not part.get("thought"))
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise Passing("no answer in response") from exc
        if finish != "STOP":
            raise _unfinished(finish)
        if not answer.strip():
            raise Passing("empty answer")
        return answer
    return call


def paced(
    call: Callable[[str], str], per_minute: float, sleep=time.sleep, clock=time.monotonic,
) -> Callable[[str], str]:
    """Start calls no closer together than the rate allows, so a shared key is not used up."""
    lock = threading.Lock()
    free_at = 0.0

    def slowed(prompt: str) -> str:
        nonlocal free_at
        with lock:
            now = clock()
            if free_at > now:
                sleep(free_at - now)
            free_at = max(now, free_at) + 60 / per_minute
        return call(prompt)
    return slowed


def patient(call: Callable[[str], str], tries: int = 5, sleep=time.sleep) -> Callable[[str], str]:
    """Wait out rate limits and brief outages in batch runs. Not for a user-facing request."""
    def retrying(prompt: str) -> str:
        for attempt in range(tries):
            try:
                return call(prompt)
            except Passing as exc:
                print(f"try {attempt + 1} of {tries} failed: {exc}", flush=True)
                if attempt == tries - 1:
                    raise
                sleep(60 if isinstance(exc, RateLimited) else 5 * (attempt + 1))
        raise AssertionError("unreachable")
    return retrying
