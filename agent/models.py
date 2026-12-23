"""Small model clients for the agent. Any failed call raises ModelUnavailable."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
from threading import Lock
from typing import Any, Protocol, Sequence
from urllib.error import HTTPError
import urllib.request

from agent import config, gate
from reader.adapters import DEFAULT_ADAPTION_BASE_URL
from reader.env import get_backend_api_key

MAX_ANSWER_TOKENS = 4096
MAX_REPLY_BYTES = 2_000_000


class ModelUnavailable(Exception):
    """No answer from a model. This is never the same as 'not stated'."""

    def __init__(self, reason: str, *, rate_limited: bool = False) -> None:
        super().__init__(reason)
        self.rate_limited = rate_limited


@dataclass
class Usage:
    """Token counts read from responses, for the credit estimate."""

    totals: dict[str, list[int]] = field(default_factory=dict)
    _lock: Lock = field(default_factory=Lock)

    def add(self, model_id: str, prompt: int, completion: int) -> None:
        with self._lock:
            entry = self.totals.setdefault(model_id, [0, 0, 0])
            entry[0] += 1
            entry[1] += prompt
            entry[2] += completion

    def credits(self) -> float:
        total = 0.0
        for model_id, (_, prompt, completion) in self.totals.items():
            price_in, price_out = config.CREDITS_PER_MILLION.get(model_id, (0.0, 0.0))
            total += (prompt * price_in + completion * price_out) / 1_000_000
        return total


class Model(Protocol):
    provider: str
    model_id: str

    def complete_json(
        self, prompt: str, *, images: Sequence[bytes], text: str | None, timeout: float,
    ) -> str:
        """Return the model's raw JSON answer."""

    def choose_tools(
        self, system: str, user: str, tools: list[dict[str, Any]], *, timeout: float,
    ) -> list[tuple[str, dict[str, Any]]]:
        """Return the name and arguments of each tool the model called."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to whatever address the reply names."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _open(request: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout)


def _post(url: str, headers: dict[str, str], body: dict[str, Any], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers}, method="POST",
    )
    try:
        with _open(request, timeout) as response:
            body = response.read(MAX_REPLY_BYTES + 1)
        if len(body) > MAX_REPLY_BYTES:
            raise ModelUnavailable("reply too large")
        payload = json.loads(body.decode("utf-8"))
    except ModelUnavailable:
        raise
    except HTTPError as exc:
        raise ModelUnavailable(f"HTTP {exc.code}", rate_limited=exc.code == 429) from None
    except Exception as exc:
        # Only the error type: messages can carry request details.
        raise ModelUnavailable(type(exc).__name__) from None
    if not isinstance(payload, dict):
        raise ModelUnavailable("unexpected response")
    return payload


def _key(name: str) -> str:
    try:
        return get_backend_api_key(name)
    except RuntimeError:
        raise ModelUnavailable("no key") from None


def _require(model: Any, request: gate.Read | gate.Plan) -> None:
    """A call made without agent/gate.py sends nothing."""
    if not gate.passed(model, request):
        raise ModelUnavailable("not allowed")


class AdaptionModel:
    provider = "adaption"

    def __init__(self, model_id: str, usage: Usage | None = None) -> None:
        self.model_id = model_id
        self.usage = usage

    def _chat(self, body: dict[str, Any], timeout: float) -> dict[str, Any]:
        if not gate.holds(self):
            raise ModelUnavailable("not allowed")
        payload = _post(
            f"{DEFAULT_ADAPTION_BASE_URL}/chat/completions",
            {"Authorization": f"Bearer {_key('ADAPTION_API_KEY')}"},
            {"model": self.model_id, "temperature": 0, "reasoning_effort": "none",
             "max_tokens": MAX_ANSWER_TOKENS, **body},
            timeout,
        )
        counts = payload.get("usage")
        if self.usage is not None and isinstance(counts, dict):
            self.usage.add(
                self.model_id, int(counts.get("prompt_tokens") or 0), int(counts.get("completion_tokens") or 0),
            )
        try:
            choice = payload["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ModelUnavailable("answer cut off")
            message = choice["message"]
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ModelUnavailable("unexpected response") from None
        if not isinstance(message, dict):
            raise ModelUnavailable("unexpected response")
        return message

    def complete_json(
        self, prompt: str, *, images: Sequence[bytes], text: str | None, timeout: float,
    ) -> str:
        _require(self, gate.Read(prompt, tuple(images), text))
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        if text is not None:
            content.append({"type": "text", "text": text})
        for image in images:
            url = "data:image/png;base64," + base64.b64encode(image).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": url}})
        message = self._chat(
            {"response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": content}]},
            timeout,
        )
        answer = message.get("content")
        if not isinstance(answer, str) or not answer.strip():
            raise ModelUnavailable("empty answer")
        return answer

    def choose_tools(
        self, system: str, user: str, tools: list[dict[str, Any]], *, timeout: float,
    ) -> list[tuple[str, dict[str, Any]]]:
        _require(self, gate.Plan(system, user, tools))
        message = self._chat(
            {
                "tools": tools, "tool_choice": "required", "parallel_tool_calls": True,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
            timeout,
        )
        calls = []
        requested = message.get("tool_calls")
        for call in requested if isinstance(requested, list) else []:
            try:
                name = str(call["function"]["name"])
                arguments = gate.strict_arguments(str(call["function"].get("arguments") or "{}"))
            except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
                name, arguments = "", {}
            calls.append((name, arguments))
        return calls


class GeminiModel:
    provider = "gemini"

    def __init__(self, model_id: str, usage: Usage | None = None) -> None:
        self.model_id = model_id
        self.usage = usage

    def complete_json(
        self, prompt: str, *, images: Sequence[bytes], text: str | None, timeout: float,
    ) -> str:
        _require(self, gate.Read(prompt, tuple(images), text))
        parts: list[dict[str, Any]] = [{"text": prompt}]
        if text is not None:
            parts.append({"text": text})
        for image in images:
            parts.append({"inline_data": {"mime_type": "image/png", "data": base64.b64encode(image).decode("ascii")}})
        payload = _post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_id}:generateContent",
            {"x-goog-api-key": _key("GEMINI_API_KEY")},
            {"contents": [{"parts": parts}],
             "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}},
            timeout,
        )
        counts = payload.get("usageMetadata")
        if self.usage is not None and isinstance(counts, dict):
            self.usage.add(
                self.model_id, int(counts.get("promptTokenCount") or 0),
                int(counts.get("candidatesTokenCount") or 0),
            )
        try:
            answer = "\n".join(
                part["text"] for part in payload["candidates"][0]["content"]["parts"]
                if isinstance(part.get("text"), str) and not part.get("thought")
            ).strip()
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ModelUnavailable("unexpected response") from None
        if not answer:
            raise ModelUnavailable("empty answer")
        return answer

    def choose_tools(
        self, system: str, user: str, tools: list[dict[str, Any]], *, timeout: float,
    ) -> list[tuple[str, dict[str, Any]]]:
        raise ModelUnavailable("tool calls are only wired for Adaption")


def build_model(provider: str, model_id: str, usage: Usage | None = None) -> Model | None:
    """Return a client, or None for a provider the agent has no access to."""
    if provider == "adaption":
        return AdaptionModel(model_id, usage)
    if provider == "gemini":
        return GeminiModel(model_id, usage)
    return None
