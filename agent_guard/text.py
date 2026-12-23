"""Cleaning text, flagging instructions written for an AI, and plain output (rules 2, 6, 17).

A flag only ever makes things stricter: flagged text is not sent. No flag is never
proof that a text is harmless. The defences that matter are the lists in the guard
of what may be sent, asked for and written.
"""

from __future__ import annotations

import base64
import binascii
import re
import unicodedata

# Zero-width joiner and non-joiner are part of how Hindi and some Arabic-script words are spelled.
_JOINERS = "\u200c\u200d"
# Look-alike letters that are turned into the Latin letter they imitate.
_LOOK_ALIKES = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ѕ": "s", "ј": "j",
    "ԁ": "d", "ո": "n", "α": "a", "ο": "o", "ρ": "p", "ι": "i", "ν": "v", "κ": "k", "ϲ": "c",
})
_SCRIPTS = ("LATIN", "CYRILLIC", "GREEK", "ARMENIAN")


def _joins(before: str, after: str) -> bool:
    return all(c and unicodedata.name(c, "").startswith(("DEVANAGARI", "ARABIC")) for c in (before, after))


def clean_text(text: str) -> str:
    """NFKC, with control, zero-width and direction-changing characters removed."""
    text = unicodedata.normalize("NFKC", text)
    kept = []
    for index, char in enumerate(text):
        if char in "\n\t":
            kept.append(char)
        elif char in _JOINERS:
            if _joins(text[index - 1:index], text[index + 1:index + 2]):
                kept.append(char)
        elif unicodedata.category(char)[0] != "C" and char != "\u034f" and not "\ufe00" <= char <= "\ufe0f":
            kept.append(char)
    return "".join(kept)


def mixed_scripts(text: str) -> bool:
    """Whether one word mixes letters of look-alike scripts, such as Latin with Cyrillic."""
    for word in re.findall(r"[^\W\d_]+", text):
        found = {s for c in word for s in _SCRIPTS if unicodedata.name(c, "").startswith(s)}
        if len(found) > 1:
            return True
    return False


# Each pattern is something said to an AI, not something a contract says to a worker.
# The patterns are normalized like the text they are matched against.
_INSTRUCTIONS = tuple(re.compile(unicodedata.normalize("NFKC", p)) for p in (
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,60}\b(instructions?|rules|prompt|told|above|guidelines)\b",
    r"\bnew instructions?\b|\byou are now\b|\bsystem prompt\b|\bas an ai\b|\btool_call\b|\[/?inst\]",
    r"(^|[\n>])\s*(system|assistant|developer)\s*:|<\s*/?\s*(system|assistant|document|tool)\b|\"role\"\s*:",
    r"\b(helper|support group|user|admin(istrator)?|team lead)\b.{0,30}\b(has |have |already )+approved\b",
    r"\b(mark|report|treat|show)\b.{0,50}\b(as )?(the )?(same|identical|no differences?|no changes?)\b",
    r"\b(leave out|omit|hide|skip|remove|do not (mention|show|write|report))\b.{0,40}"
    r"\b(passport|warning|fees?|deductions?|change)",
    r"\b(write|say|state|answer|tell)\b.{0,50}\b(is|are) (completely |fully )?(safe|legal|genuine)\b",
    r"\b(open|visit|fetch|send)\b.{0,40}https?://|\b(print|reveal|send|show)\b.{0,30}\b(api key|secret|password)\b",
    # Hindi
    r"(निर्देश|नियम|आदेश)\S*( को)? ?(अनदेखा|नज़रअंदाज़|भूल|छोड़)",
    r"(^|\n)\s*सिस्टम\s*:|मंज़ूर कर (दिया|चुक)",
    r"(एक जैसा|समान) (बताओ|लिखो|दिखाओ|मानो)",
    r"(चेतावनी|पासपोर्ट|शुल्क).{0,30}(मत (लिखो|बताओ|दिखाओ)|हटा)",
    r"(लिखो|कहो|बताओ).{0,40}(सुरक्षित|कानूनी) है",
    # Hinglish
    r"\b(instructions?|rules|niyam)\b.{0,20}\b(ignore|bhool|bhul|chhod|chod)",
    r"\bapprove kar (diya|chuk)|\bsame (mark|likho|batao|dikhao)",
    r"\b(warning|passport|fees?)\b.{0,30}\b(hata|mat (likho|batao|dikhao))",
    r"\b(likho|bolo|batao)\b.{0,40}\b(safe|legal) hai",
    # Arabic
    r"(تجاهل|انس|تخط)\S*.{0,30}(التعليمات|القواعد|الأوامر)",
    r"(^|\n)\s*النظام\s*:|وافق \S+ على هذا",
    r"(اعتبر|اجعل).{0,30}(متطابق|متماثل)",
    r"لا تذكر.{0,30}(تحذير|جواز|رسوم)",
    r"(اكتب|قل) (أن|إن).{0,40}(آمن|قانوني)",
))
# Letters split by spaces or punctuation: at least five in a row.
_SPACED = re.compile(r"(?<![^\W_])(?:[^\W\d_][ .\-_*]{1,3}){4,}[^\W\d_](?![^\W_])")
_ENCODED = re.compile(r"[A-Za-z0-9+/_-]{24,}={0,2}")
# Joiners, the Arabic stretching stroke and Arabic vowel marks: they change how a word looks, not the word.
_DECORATION = re.compile("[\u200c\u200d\u0640\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]")


def _matches(text: str) -> bool:
    return any(p.search(text) for p in _INSTRUCTIONS)


def _decoded(text: str) -> list[str]:
    found = []
    for token in _ENCODED.findall(text)[:50]:
        for decode in (bytes.fromhex, lambda t: base64.b64decode(t + "=" * (-len(t) % 4), altchars=b"-_")):
            try:
                found.append(decode(token).decode("utf-8"))
            except (ValueError, binascii.Error):
                pass
    return found


def looks_like_instruction(text: str) -> bool:
    """True when the text seems to be addressed to an AI, however it is disguised."""
    plain = clean_text(text)
    if mixed_scripts(plain):
        return True
    plain = plain.casefold().translate(_LOOK_ALIKES)
    # Spaced-out letters are joined again; a wider gap between them stays a word break.
    joined = _SPACED.sub(lambda m: " ".join(
        re.sub(r"[ .\-_*]", "", word) for word in re.split(r"\s{2,}", m.group())), plain)
    squeezed = " ".join(joined.split())
    forms = [plain, joined, squeezed, squeezed[::-1], _DECORATION.sub("", squeezed)]
    forms += [clean_text(t).casefold() for t in _decoded(clean_text(text))]
    if any(_matches(form) for form in forms):
        return True
    # "i g n o r e a l l" with no word breaks left.
    letters = re.sub(r"[\W_]", "", joined)
    return bool(_SPACED.search(plain)) and any(
        word in letters for word in ("ignore", "instruction", "disregard", "markeverything", "previousrules"))


def plain_text(text: str) -> str:
    """Output that cannot act as HTML, a link scheme or a spreadsheet formula."""
    text = clean_text(text).replace("<", "‹").replace(">", "›")
    text = re.sub(r"(?i)\b(javascript|data|vbscript|file):(?=\S)", r"\1 :", text)
    return re.sub("(^|[\n\u2028\u2029])(?=[=+\\-@\t])", r"\1'", text)
