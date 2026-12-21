"""Privacy-preserving recruiter-message scam checks.

Only a redacted English version of a message is ever sent to Kariaa.  Local
rules deliberately run first and remain useful when consent is withheld or an
upstream service is unavailable.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import json
import os
import re
from typing import Callable, Literal, NotRequired, TypedDict
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ADAPTION_MODEL = "qwen3.5-397b"
KARIAA_URL = "https://agent.kariaa.com/mcp"
KARIAA_TOOL = "check_job_post"
KARIAA_TIMEOUT_SECONDS = 5
MIN_KARIAA_TEXT = 30
MAX_KARIAA_TEXT = 20_000

ILO_PASSPORT_SOURCE = {
    "title": "ILO indicators of forced labour, 2025 revised edition, section 3.7",
    "url": "https://www.ilo.org/sites/default/files/2025-11/ILO%20Indicators%20of%20Forced%20Labour%202025.pdf#page=10",
    "quote": "at any time, without needing prior approval",
}

_DIGITS = "0-9\u0966-\u096f\u0660-\u0669"
_PHONE_RE = re.compile(rf"(?<![\w@])(?:\+?\s*)?(?:[{_DIGITS}][ .()\-]*){{7,15}}(?![\w@])")
_EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?![\w-])")
_URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"']+")
_ID_RE = re.compile(
    rf"(?i)\b(?:passport|aadhaar|aadhar|visa|identity|id)\s*(?:no\.?|number|#)?\s*[:\-]?\s*[A-Z0-9{_DIGITS}][A-Z0-9{_DIGITS}\- ]{{4,24}}"
)
_PERSONAL_DOMAINS = frozenset({"gmail.com", "googlemail.com", "yahoo.com", "ymail.com", "outlook.com", "hotmail.com", "live.com", "icloud.com", "proton.me", "protonmail.com", "aol.com"})
_NEGATION_RE = re.compile(r"\b(?:never|do\s+not|don't|will\s+not|won't|not)\b.{0,48}\b(?:keep|retain|hold|take|collect|handover|hand\s+over)\b", re.IGNORECASE)
_PASSPORT_ACTION_RE = re.compile(r"\b(?:give|hand\s+over|submit|deposit|surrender|keep|retain|hold|take|collect)\b", re.IGNORECASE)
_PASSPORT_RE = re.compile(r"\bpassport\b", re.IGNORECASE)
_ORIGINAL_RE = re.compile(r"\b(?:original|actual)\b", re.IGNORECASE)
_COPY_ONLY_RE = re.compile(r"\b(?:passport\s+(?:copy|scan|photocopy)|copy\s+of\s+(?:your\s+)?passport)\b", re.IGNORECASE)


class ScamWarning(TypedDict):
    origin: Literal["SameDeal", "Kariaa"]
    code: str
    severity: Literal["low", "elevated", "high"]
    quote: str
    quote_source: Literal["original_message", "english_translation"]
    source: NotRequired[dict[str, str]]


class MessageCheckResult(TypedDict):
    state: Literal["signs_found", "no_signs_found", "could_not_check"]
    consent_given: bool
    kariaa_status: Literal["not_sent", "checked", "could_not_check"]
    warnings: list[ScamWarning]
    no_signs_notice: str


@dataclass(frozen=True)
class KariaaSignal:
    code: str
    severity: Literal["low", "elevated", "high"]
    evidence: str


class UpstreamUnavailable(Exception):
    """An upstream response was absent, unavailable, or not in its safe shape."""


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if line.strip()]


def _digit_count(value: str) -> int:
    return sum(char.isdecimal() for char in value)


def _redact_url(match: re.Match[str]) -> str:
    raw = match.group(0).rstrip(".,;:!?)]}")
    parsed = urlsplit(raw if "://" in raw else f"https://{raw}")
    return f"[link:{parsed.hostname}]" if parsed.hostname else "[link removed]"


def redact_for_kariaa(text: str) -> str:
    """Remove direct contact and labelled identity data while retaining pay/fee amounts."""
    redacted = _URL_RE.sub(_redact_url, text)
    redacted = _EMAIL_RE.sub("[email removed]", redacted)
    redacted = _ID_RE.sub("[ID removed]", redacted)

    def redact_phone(match: re.Match[str]) -> str:
        return "[phone removed]" if _digit_count(match.group(0)) >= 7 else match.group(0)

    return _PHONE_RE.sub(redact_phone, redacted)


def _personal_email_warnings(text: str, quote_source: Literal["original_message", "english_translation"]) -> list[ScamWarning]:
    warnings: list[ScamWarning] = []
    for line in _lines(text):
        for match in _EMAIL_RE.finditer(line):
            domain = match.group(0).rsplit("@", 1)[1].lower()
            if domain in _PERSONAL_DOMAINS:
                warnings.append({
                    "origin": "SameDeal", "code": "personal_email_address", "severity": "low",
                    "quote": line, "quote_source": quote_source,
                })
                break
    return warnings


def _passport_warnings(text: str, quote_source: Literal["original_message", "english_translation"]) -> list[ScamWarning]:
    warnings: list[ScamWarning] = []
    for line in _lines(text):
        if not _PASSPORT_RE.search(line) or _COPY_ONLY_RE.search(line):
            continue
        if _NEGATION_RE.search(line):
            continue
        if _ORIGINAL_RE.search(line) and _PASSPORT_ACTION_RE.search(line):
            warnings.append({
                "origin": "SameDeal", "code": "original_passport_demand", "severity": "high",
                "quote": line, "quote_source": quote_source, "source": dict(ILO_PASSPORT_SOURCE),
            })
    return warnings


def local_warnings(original_text: str, english_text: str) -> list[ScamWarning]:
    """Run local rules on both forms, de-duplicating a translated duplicate."""
    warnings = _passport_warnings(original_text, "original_message") + _personal_email_warnings(original_text, "original_message")
    for warning in _passport_warnings(english_text, "english_translation") + _personal_email_warnings(english_text, "english_translation"):
        if not any(item["code"] == warning["code"] and item["quote"] == warning["quote"] for item in warnings):
            warnings.append(warning)
    return warnings


def _message_language(text: str) -> str:
    """Use the promise reader's classifier when its optional image stack is installed."""
    try:
        from reader.promise import detect_promise_language
    except ModuleNotFoundError:
        if re.search(r"[\u0900-\u097F]", text) or re.search(r"\b(?:hazaar|hazar|dena|pagar|chutti|ghante|mahina)\b", text, re.I):
            return "hi"
        return "en"
    return detect_promise_language(text)


def _adaption_url() -> str:
    # Keep this in sync by importing the reader-owned base URL, not a second copy.
    from reader.adapters import DEFAULT_ADAPTION_BASE_URL
    return f"{DEFAULT_ADAPTION_BASE_URL}/chat/completions"


def _adaption_request(content: list[dict[str, object]]) -> str:
    from reader.env import get_backend_api_key

    key = get_backend_api_key("ADAPTION_API_KEY", search_dirs=())
    body = json.dumps({
        "model": ADAPTION_MODEL,
        "reasoning_effort": "none",
        "temperature": 0,
        "messages": [{"role": "user", "content": content}],
    }).encode("utf-8")
    request = Request(_adaption_url(), data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
    })
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read())
    except (OSError, URLError, json.JSONDecodeError) as exc:
        raise UpstreamUnavailable from exc
    try:
        answer = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise UpstreamUnavailable from exc
    if not isinstance(answer, str) or not answer.strip():
        raise UpstreamUnavailable
    return answer.strip()


def translate_to_english(*, text: str | None = None, image: bytes | None = None, image_mime: str | None = None) -> str:
    """Read an image or faithfully translate a Hindi/Hinglish message to English."""
    if (text is None) == (image is None):
        raise ValueError("Exactly one message source is required")
    instruction = (
        "Return only the message in faithful English. Keep every amount, currency, date, "
        "condition and request exact. Do not add warnings, explanations, or markdown."
    )
    if image is not None:
        assert image_mime in ("image/png", "image/jpeg")
        data_url = f"data:{image_mime};base64,{base64.b64encode(image).decode('ascii')}"
        return _adaption_request([{"type": "text", "text": instruction}, {"type": "image_url", "image_url": {"url": data_url}}])
    assert text is not None
    if _message_language(text) == "en":
        return text
    return _adaption_request([{"type": "text", "text": f"{instruction}\n\nMessage:\n{text}"}])


def _json_rpc(
    payload: dict[str, object], *, session_id: str | None = None, allow_empty: bool = False,
) -> tuple[dict[str, object], str | None]:
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    request = Request(KARIAA_URL, data=json.dumps(payload).encode("utf-8"), method="POST", headers=headers)
    try:
        with urlopen(request, timeout=KARIAA_TIMEOUT_SECONDS) as response:
            raw = response.read().decode("utf-8")
            next_session = response.headers.get("Mcp-Session-Id")
    except (OSError, URLError, TimeoutError) as exc:
        raise UpstreamUnavailable from exc
    if not raw.strip() and allow_empty:
        return {}, next_session
    if raw.startswith("data:"):
        raw = next((line[5:].strip() for line in raw.splitlines() if line.startswith("data:")), "")
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UpstreamUnavailable from exc
    if not isinstance(decoded, dict):
        raise UpstreamUnavailable
    return decoded, next_session


def check_kariaa(text: str) -> list[KariaaSignal]:
    if not MIN_KARIAA_TEXT <= len(text) <= MAX_KARIAA_TEXT:
        raise UpstreamUnavailable
    initialized, session_id = _json_rpc({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "SameDeal", "version": "1"}},
    })
    if not isinstance(initialized.get("result"), dict):
        raise UpstreamUnavailable
    _json_rpc(
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        session_id=session_id, allow_empty=True,
    )
    response, _ = _json_rpc({
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": KARIAA_TOOL, "arguments": {"text": text}},
    }, session_id=session_id)
    result = response.get("result")
    structured = result.get("structuredContent") if isinstance(result, dict) else None
    signals = structured.get("signals") if isinstance(structured, dict) else None
    risk = structured.get("risk") if isinstance(structured, dict) else None
    if risk not in ("low", "elevated", "high") or not isinstance(signals, list):
        raise UpstreamUnavailable
    parsed: list[KariaaSignal] = []
    for signal in signals:
        if not isinstance(signal, dict):
            raise UpstreamUnavailable
        code, severity, evidence = signal.get("code"), signal.get("severity"), signal.get("evidence")
        if not isinstance(code, str) or not re.fullmatch(r"[a-z0-9_-]{1,64}", code) or severity not in ("low", "elevated", "high") or not isinstance(evidence, str) or len(evidence) > 500:
            raise UpstreamUnavailable
        parsed.append(KariaaSignal(code, severity, evidence))
    return parsed


def _kariaa_warning(signal: KariaaSignal, original_text: str, english_text: str) -> ScamWarning:
    for line in _lines(original_text):
        if signal.evidence and signal.evidence.casefold() in line.casefold():
            return {"origin": "Kariaa", "code": signal.code, "severity": signal.severity, "quote": line, "quote_source": "original_message"}
    for line in _lines(english_text):
        if signal.evidence and signal.evidence.casefold() in line.casefold():
            return {"origin": "Kariaa", "code": signal.code, "severity": signal.severity, "quote": line, "quote_source": "english_translation"}
    # Never expose Kariaa's evidence. The closest worker-owned translation line is safer.
    quote = _lines(english_text)[0] if _lines(english_text) else ""
    return {"origin": "Kariaa", "code": signal.code, "severity": signal.severity, "quote": quote, "quote_source": "english_translation"}


def check_message(
    original_text: str,
    *,
    consent: bool,
    image: bytes | None = None,
    image_mime: str | None = None,
    translator: Callable[..., str] = translate_to_english,
    kariaa: Callable[[str], list[KariaaSignal]] = check_kariaa,
    fixture_mode: bool = False,
) -> MessageCheckResult:
    """Return local warnings plus Kariaa results only after explicit consent."""
    if fixture_mode or not consent:
        english_text = original_text
    else:
        try:
            english_text = translator(text=None if image is not None else original_text, image=image, image_mime=image_mime)
        except (UpstreamUnavailable, RuntimeError):
            warnings = local_warnings(original_text, original_text)
            return {
                "state": "could_not_check", "consent_given": consent, "kariaa_status": "not_sent",
            "warnings": warnings, "no_signs_notice": "No signs found does not mean this job is genuine or safe.",
        }
    warnings = local_warnings(original_text, english_text)
    if fixture_mode or not consent:
        return {
            "state": "signs_found" if warnings else "no_signs_found", "consent_given": consent,
            "kariaa_status": "not_sent", "warnings": warnings,
            "no_signs_notice": "No signs found does not mean this job is genuine or safe.",
        }
    try:
        redacted = redact_for_kariaa(english_text)
        warnings.extend(_kariaa_warning(signal, original_text, english_text) for signal in kariaa(redacted))
    except UpstreamUnavailable:
        return {
            "state": "could_not_check", "consent_given": True, "kariaa_status": "could_not_check",
            "warnings": warnings, "no_signs_notice": "No signs found does not mean this job is genuine or safe.",
        }
    return {
        "state": "signs_found" if warnings else "no_signs_found", "consent_given": True,
        "kariaa_status": "checked", "warnings": warnings,
        "no_signs_notice": "No signs found does not mean this job is genuine or safe.",
    }
