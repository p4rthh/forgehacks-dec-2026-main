"""Swappable AI model adapter interface for dual-family document reading."""

from __future__ import annotations

from abc import ABC, abstractmethod
import base64
import json
import time
from typing import Any, Callable
import urllib.error
import urllib.request

from reader.env import get_backend_api_key
from reader.preprocess import PageImage
from reader.prompts import build_extraction_prompt, build_promise_extraction_prompt
from reader.schema import ALL_FACT_NAMES, FACT_NAMES, RawFactExtraction, ReadMode

DEFAULT_ADAPTION_BASE_URL = "https://api.prod.adaptionlabs.ai/api/v1"


def _strict_flag(raw: Any) -> bool | None:
    """Read a JSON boolean flag. None means the model sent something else.

    bool("false") is True, which would turn an unrestricted deduction clause into
    a conditional one, so only real booleans and the words true/false count.
    """
    if raw is None or raw is False:
        return False
    if raw is True:
        return True
    if isinstance(raw, str):
        return {"true": True, "false": False}.get(raw.strip().lower())
    return None


_STATUSES = ("read", "not_stated", "cannot_verify")


class _JsonObject(dict):
    """A JSON object that remembers the names it was given twice with different answers."""

    conflicting: frozenset[str] = frozenset()


def _conflicted(value: Any) -> bool:
    """A name answered twice, here or anywhere inside."""
    if getattr(value, "conflicting", None):
        return True
    inside = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return any(map(_conflicted, inside))


def _same_answer(first: Any, second: Any) -> bool:
    """Whether a repeat says the same again. To == alone, True is 1 and a conflict is invisible."""
    if _conflicted(first) or _conflicted(second):
        return False
    return json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def _json_object(pairs: list[tuple[str, Any]]) -> _JsonObject:
    found = _JsonObject()
    conflicting = set()
    for key, value in pairs:
        if key in found and not _same_answer(found[key], value):
            conflicting.add(key)
        found[key] = value
    found.conflicting = frozenset(conflicting)
    return found


def _unanswered(fact_name: str) -> RawFactExtraction:
    """No usable answer, which is not the same as the model saying "not stated"."""
    return RawFactExtraction(fact=fact_name, status="cannot_verify")


def _raw_fact(fact_name: str, entry: dict[str, Any]) -> RawFactExtraction:
    if getattr(entry, "conflicting", None):
        return _unanswered(fact_name)
    from_header = _strict_flag(entry.get("from_header"))
    conditional_only = _strict_flag(entry.get("conditional_only"))
    status = entry.get("status")
    if status not in _STATUSES or from_header is None or conditional_only is None:
        status = "cannot_verify"
    return RawFactExtraction(
        fact=fact_name,
        status=status,
        value=entry.get("value"),
        unit=entry.get("unit"),
        source_text=entry.get("source_text"),
        page=entry.get("page"),
        from_header=bool(from_header),
        conditional_only=bool(conditional_only),
    )


def parse_model_json_response(payload_text: str) -> dict[str, RawFactExtraction]:
    """Parse a model's JSON response into RawFactExtraction objects, tolerating prose/notes."""
    cleaned = payload_text.strip()
    if "```" in cleaned:
        start_fence = cleaned.find("```")
        end_fence = cleaned.find("```", start_fence + 3)
        if end_fence != -1:
            inner = cleaned[start_fence + 3 : end_fence].strip()
            if inner.lower().startswith("json"):
                inner = inner[4:].strip()
            cleaned = inner

    decoder = json.JSONDecoder(object_pairs_hook=_json_object)
    data: Any = None
    pos = 0
    while True:
        brace_idx = cleaned.find("{", pos)
        if brace_idx == -1:
            break
        try:
            candidate, end_idx = decoder.raw_decode(cleaned, idx=brace_idx)
        except json.JSONDecodeError:
            pos = brace_idx + 1
            continue
        if isinstance(candidate, dict) and ("facts" in candidate or any(k in candidate for k in ALL_FACT_NAMES)):
            data = candidate
            break
        if data is None and isinstance(candidate, dict):
            data = candidate
        pos = end_idx

    if data is None:
        raise ValueError("Model response contained no valid JSON facts object")

    raw_container = data.get("facts", data) if isinstance(data, dict) else {}
    if "facts" in getattr(data, "conflicting", ()):
        raw_container = {}
    # A fact answered twice with different answers has no answer: neither one is picked.
    twice: set[str] = set()
    if isinstance(raw_container, list):
        raw_facts: dict[str, Any] = {}
        for item in raw_container:
            if "fact" in getattr(item, "conflicting", ()):
                raise ValueError("Model response named two facts in one entry")
            if not isinstance(item, dict) or not isinstance(item.get("fact"), str):
                continue
            name = item["fact"]
            if name in raw_facts and not _same_answer(raw_facts[name], item):
                twice.add(name)
            raw_facts[name] = item
    elif isinstance(raw_container, dict):
        raw_facts = raw_container
        twice.update(getattr(raw_container, "conflicting", ()))
    else:
        raw_facts = {}
    # A refusal, an empty reply or a cut-off reply names no fact. Reading that as "not stated"
    # would tell a worker the contract leaves out what was promised.
    if not any(isinstance(raw_facts.get(name), dict) for name in ALL_FACT_NAMES):
        raise ValueError("Model response contained no valid JSON facts object")
    parsed: dict[str, RawFactExtraction] = {}

    for fact_name in FACT_NAMES:
        entry = raw_facts.get(fact_name)
        # A fact the reply left out was not looked at, which is not the same as not stated.
        if fact_name in twice or not isinstance(entry, dict):
            parsed[fact_name] = _unanswered(fact_name)
            continue
        parsed[fact_name] = _raw_fact(fact_name, entry)
    for fact_name in ALL_FACT_NAMES:
        if fact_name in parsed:
            continue
        entry = raw_facts.get(fact_name)
        if fact_name in twice:
            parsed[fact_name] = _unanswered(fact_name)
        elif isinstance(entry, dict):
            parsed[fact_name] = _raw_fact(fact_name, entry)
    return parsed


def extract_anthropic_text_blocks(payload: dict[str, Any]) -> str:
    """Extract and join text blocks by block['type'] == 'text' from Anthropic Messages API payload."""
    blocks = payload.get("content", [])
    text_parts = [
        block.get("text", "")
        for block in blocks
        if isinstance(block, dict) and block.get("type") == "text"
    ]
    joined = "\n".join(part for part in text_parts if part).strip()
    if not joined:
        raise ValueError("Anthropic response contained no text blocks")
    return joined


class ModelAdapter(ABC):
    """Minimal swappable interface for any vision/document model (Adaption, Gemini, Claude, OpenAI)."""

    family: str
    model_id: str

    @abstractmethod
    def read_document(
        self,
        pages: list[PageImage],
        mode: ReadMode,
        language_hint: str = "ar",
        document_kind: str = "contract",
    ) -> dict[str, RawFactExtraction]:
        """Extract the 11 raw facts from document pages or promise text."""


def _prompt_for_kind(mode: ReadMode, language_hint: str, document_kind: str) -> str:
    if document_kind == "promise":
        return build_promise_extraction_prompt(mode=mode, language_hint=language_hint)
    return build_extraction_prompt(mode=mode, language_hint=language_hint)


class CallableAdapter(ModelAdapter):
    """Adapter backed by a Python callable (ideal for tests and local evaluators)."""

    def __init__(
        self,
        fn: Callable[[list[PageImage], ReadMode, str], dict[str, RawFactExtraction]],
        family: str,
        model_id: str,
    ) -> None:
        self._fn = fn
        self.family = family
        self.model_id = model_id

    def read_document(
        self,
        pages: list[PageImage],
        mode: ReadMode,
        language_hint: str = "ar",
        document_kind: str = "contract",
    ) -> dict[str, RawFactExtraction]:
        return self._fn(pages, mode, language_hint)


class OpenAICompatibleVisionAdapter(ModelAdapter):
    """Adapter for OpenAI-compatible vision endpoints (Adaption, OpenAI)."""

    def __init__(
        self,
        model_id: str,
        family: str = "adaption",
        base_url: str = DEFAULT_ADAPTION_BASE_URL,
        api_key_env: str = "ADAPTION_API_KEY",
        timeout_s: float = 60.0,
        reasoning_effort: str | None = None,
    ) -> None:
        self.model_id = model_id
        self.family = family
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.timeout_s = timeout_s
        self.reasoning_effort = reasoning_effort
        self.last_call_meta: dict[str, Any] | None = None

    def read_document(
        self,
        pages: list[PageImage],
        mode: ReadMode,
        language_hint: str = "ar",
        document_kind: str = "contract",
    ) -> dict[str, RawFactExtraction]:
        self.last_call_meta = None
        api_key = get_backend_api_key(self.api_key_env)

        prompt = _prompt_for_kind(mode=mode, language_hint=language_hint, document_kind=document_kind)

        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for page in pages:
            if page.text is not None:
                content.append({"type": "text", "text": page.text})
            if page.png_bytes:
                b64 = base64.b64encode(page.png_bytes).decode("ascii")
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{page.mime_type};base64,{b64}"},
                    }
                )

        request_payload: dict[str, Any] = {
            "model": self.model_id,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": content}],
        }
        if self.reasoning_effort is not None:
            request_payload["reasoning_effort"] = self.reasoning_effort
        body = json.dumps(request_payload).encode("utf-8")

        req = urllib.request.Request(
            url=f"{self.base_url}/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        # Single request with no automatic retry loop on 429 rate limits.
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    raw_detail = exc.read().decode("utf-8", errors="replace").strip()
                except Exception:
                    raw_detail = ""
                detail = raw_detail.replace(api_key, "[redacted]")[:300]
                parts = [f"{self.family} API rate limited (HTTP 429) for model {self.model_id}"]
                if retry_after:
                    parts.append(f"retry_after={retry_after}")
                if detail:
                    parts.append(detail)
                raise RuntimeError("; ".join(parts)) from exc
            raise
        elapsed_s = time.perf_counter() - t0

        if not isinstance(payload, dict):
            raise ValueError(f"{self.family} response for model {self.model_id} was not a JSON object")

        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ValueError(f"{self.family} response for model {self.model_id} contained no choices")

        choice = choices[0]
        finish_reason = choice.get("finish_reason")
        if finish_reason == "length":
            raise ValueError(
                f"{self.family} response for model {self.model_id} was cut off (finish_reason='length')"
            )

        message = choice.get("message")
        raw_content = message.get("content") if isinstance(message, dict) else None
        if isinstance(raw_content, list):
            text_chunks = [
                part.get("text", "")
                for part in raw_content
                if isinstance(part, dict)
                and part.get("type") == "text"
                and isinstance(part.get("text"), str)
            ]
            text = "\n".join(chunk for chunk in text_chunks if chunk).strip()
        elif isinstance(raw_content, str):
            text = raw_content.strip()
        else:
            text = ""

        if not text:
            reason = f" (finish_reason={finish_reason!r})" if finish_reason else ""
            raise ValueError(f"{self.family} response for model {self.model_id} was empty{reason}")

        self.last_call_meta = {
            "elapsed_s": round(elapsed_s, 3),
            "finish_reason": finish_reason,
            "usage": payload.get("usage"),
            "model": payload.get("model", self.model_id),
            "reasoning_effort": self.reasoning_effort,
        }
        return parse_model_json_response(text)


class GeminiVisionAdapter(ModelAdapter):
    """Adapter for Google Gemini generateContent REST API (free-tier default, no 429 retries)."""

    def __init__(
        self,
        model_id: str = "gemini-3.8-flash",
        family: str = "gemini",
        api_key_env: str = "GEMINI_API_KEY",
        timeout_s: float = 60.0,
        thinking_level: str | None = None,
    ) -> None:
        self.thinking_level = thinking_level
        self.model_id = model_id
        self.family = family
        self.api_key_env = api_key_env
        self.timeout_s = timeout_s
        self.last_call_meta: dict[str, Any] | None = None

    def read_document(
        self,
        pages: list[PageImage],
        mode: ReadMode,
        language_hint: str = "ar",
        document_kind: str = "contract",
    ) -> dict[str, RawFactExtraction]:
        self.last_call_meta = None
        api_key = get_backend_api_key(self.api_key_env)

        prompt = _prompt_for_kind(mode=mode, language_hint=language_hint, document_kind=document_kind)

        parts: list[dict[str, Any]] = [{"text": prompt}]
        for page in pages:
            if page.text is not None:
                parts.append({"text": page.text})
            if page.png_bytes:
                part: dict[str, Any] = {
                    "inline_data": {
                        "mime_type": page.mime_type,
                        "data": base64.b64encode(page.png_bytes).decode("ascii"),
                    }
                }
                if page.ultra_high:
                    part["media_resolution"] = {"level": "MEDIA_RESOLUTION_ULTRA_HIGH"}
                parts.append(part)

        generation_config: dict[str, Any] = {
            "temperature": 0,
            "responseMimeType": "application/json",
        }
        if self.thinking_level:
            generation_config["thinkingConfig"] = {"thinkingLevel": self.thinking_level}
        body = json.dumps(
            {"contents": [{"parts": parts}], "generationConfig": generation_config}
        ).encode("utf-8")

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_id}:generateContent"
        req = urllib.request.Request(
            url=url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
            method="POST",
        )
        # Single request with no automatic retry loop on 429 rate limits.
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        elapsed_s = time.perf_counter() - t0

        candidates = payload.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini response contained no candidates")
        if candidates[0].get("finishReason") == "MAX_TOKENS":
            raise ValueError(f"Gemini response for model {self.model_id} was cut off")
        parts_out = candidates[0].get("content", {}).get("parts", [])
        text_chunks = [
            part.get("text", "")
            for part in parts_out
            if isinstance(part, dict) and isinstance(part.get("text"), str) and not part.get("thought")
        ]
        text = "\n".join(chunk for chunk in text_chunks if chunk).strip()
        if not text:
            raise ValueError("Gemini response contained no text parts")
        self.last_call_meta = {
            "elapsed_s": round(elapsed_s, 3),
            "finish_reason": candidates[0].get("finishReason"),
            "usage": payload.get("usageMetadata"),
            "model": payload.get("modelVersion", self.model_id),
        }
        return parse_model_json_response(text)


class AnthropicVisionAdapter(ModelAdapter):
    """Adapter for Anthropic Messages REST API using ANTHROPIC_API_KEY."""

    def __init__(
        self,
        model_id: str = "claude-sonnet-5-5",
        family: str = "claude",
        api_key_env: str = "ANTHROPIC_API_KEY",
        timeout_s: float = 60.0,
        max_tokens: int = 4096,
    ) -> None:
        self.model_id = model_id
        self.family = family
        self.api_key_env = api_key_env
        self.timeout_s = timeout_s
        self.max_tokens = max_tokens

    def read_document(
        self,
        pages: list[PageImage],
        mode: ReadMode,
        language_hint: str = "ar",
        document_kind: str = "contract",
    ) -> dict[str, RawFactExtraction]:
        api_key = get_backend_api_key(self.api_key_env)

        prompt = _prompt_for_kind(mode=mode, language_hint=language_hint, document_kind=document_kind)

        content: list[dict[str, Any]] = []
        for page in pages:
            if page.text is not None:
                content.append({"type": "text", "text": page.text})
            if page.png_bytes:
                content.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": page.mime_type,
                            "data": base64.b64encode(page.png_bytes).decode("ascii"),
                        },
                    }
                )
        content.append({"type": "text", "text": prompt})

        body = json.dumps(
            {
                "model": self.model_id,
                "max_tokens": self.max_tokens,
                "messages": [{"role": "user", "content": content}],
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            url="https://api.anthropic.com/v1/messages",
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            payload = json.loads(resp.read().decode("utf-8"))

        if payload.get("stop_reason") == "max_tokens":
            raise ValueError(f"Anthropic response for model {self.model_id} was cut off")
        text = extract_anthropic_text_blocks(payload)
        return parse_model_json_response(text)
