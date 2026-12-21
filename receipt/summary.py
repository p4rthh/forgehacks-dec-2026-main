"""Fixed-template worker take-away summary in English and Hindi.

No AI generates any text here: every sentence comes from fixed templates filled
deterministically from a CheckResult. Official contacts match web/src/lib/next-steps.ts
(last checked 2026-12-18).

Every Hindi string is marked `# REVIEW` until checked by a native Hindi speaker.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re
from typing import Literal, TypedDict

from api.formats import (
    CheckResult,
    ComparedFact,
    Fact,
    FactName,
    Indicator,
    RuleFlag,
    WarningSign,
)
from engine.compare import is_free_housing

ReceiptLanguage = Literal["en", "hi"]

# Seriousness order: passport and fees first, then pay/deductions, hours, days off, then the rest.
FACT_PRIORITY: tuple[FactName, ...] = (
    "passport_kept_by_employer",
    "recruitment_fees_paid_by",
    "basic_pay",
    "allowances",
    "total_pay",
    "deductions_permitted",
    "daily_hours",
    "days_off",
    "job_title",
    "contract_length_months",
    "probation_days",
)
_FACT_RANK: dict[FactName, int] = {name: idx for idx, name in enumerate(FACT_PRIORITY)}

# Official Government of India contacts copied verbatim from web/src/lib/next-steps.ts (checked 2026-12-18).
_MEA_OVERVIEW_URL = (
    "https://www.mea.gov.in/images/pdf/01-Overview-of-work-of-Overseas-Employment-21-04-2026.pdf"
)
_HELPLINE_TOLL_FREE = "1800 11 3090"
_HELPLINE_OVERSEAS = "+91 11 2688 5021"
_MADAD_URL = "https://www.madad.gov.in/madad/"
_EMIGRATE_URL = "https://emigrate.gov.in/"
_MONEY_RE = re.compile(r"^([a-z]{3})\s*(?:/|per\s+)(month|year)$", re.IGNORECASE)
_HTTP_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
_NUMERIC_FACTS = frozenset({
    "basic_pay", "allowances", "total_pay", "daily_hours",
    "days_off", "contract_length_months", "probation_days",
})


class ReceiptFactLine(TypedDict):
    fact: FactName
    label: str
    promised: str
    contract: str
    direction: Literal["worse", "better", "undetermined"] | None
    text: str


class ReceiptWarningLine(TypedDict):
    fact: FactName
    fact_label: str
    indicator: Indicator
    indicator_name: str
    text: str
    source_title: str
    source_url: str


class ReceiptRuleLine(TypedDict):
    rule_id: str
    fact: str
    contract_says: str
    rule_says: str
    text: str
    source_title: str
    source_url: str


class ReceiptContact(TypedDict):
    name: str
    description: str
    phone: str | None
    overseas_phone: str | None
    url: str | None
    source_url: str


class ReceiptSource(TypedDict):
    title: str
    url: str


class Receipt(TypedDict):
    language: ReceiptLanguage
    title: str
    invented_notice: str | None
    disclaimers: list[str]
    clean_note: str | None
    changed: list[ReceiptFactLine]
    missing_from_contract: list[ReceiptFactLine]
    not_mentioned: list[ReceiptFactLine]
    contract_only: list[ReceiptFactLine]
    could_not_verify: list[ReceiptFactLine]
    warning_signs: list[ReceiptWarningLine]
    rule_differences: list[ReceiptRuleLine]
    next_steps: list[str]
    contacts: list[ReceiptContact]
    sources: list[ReceiptSource]
    whatsapp_text: str


_STRINGS: dict[ReceiptLanguage, dict[str, object]] = {
    "en": {
        "title": "SameDeal — Contract Check Summary",
        "invented": "Invented example. Not a real person, employer, or contract.",
        "disclaimers": [
            "SameDeal shows differences between two documents. It is not legal advice.",
            "No differences found does not mean the contract is safe.",
        ],
        "clean_note": (
            "No differences were found in the terms we could compare. "
            "No differences found does not mean the contract is safe."
        ),
        "sections": {
            "changed": "Changed from promise",
            "missing_from_contract": "Missing from contract (promised, left out of contract)",
            "not_mentioned": "Not mentioned in either document",
            "contract_only": "Only in contract (not in promise)",
            "could_not_verify": "Could not verify (we do not guess)",
            "warning_signs": "Warning signs to look into (not proof)",
            "rule_differences": "Differences from published official rules",
            "next_steps": "What you can do next",
            "contacts": "Official Government of India contacts (checked 18 Dec 2026)",
            "sources": "Sources",
        },
        "direction": {
            "worse": "worse than promised",
            "better": "better than promised",
            "undetermined": "different, direction unclear",
        },
        "not_written": "Not written",
        "could_not_verify_value": "Could not verify",
        "unit_not_recorded": "unit not recorded",
        "promised_label": "Promised",
        "contract_label": "Contract",
        "source_label": "Source",
        "rule_label": "Published rule",
        "changed_line": "{label}: Promised {promised} -> Contract {contract} ({direction})",
        "changed_line_plain": "{label}: Promised {promised} -> Contract {contract}",
        "missing_line": "{label}: Promised {promised}; not written in contract",
        "not_mentioned_line": "{label}: Not mentioned in either document",
        "contract_only_line": "{label}: Only in contract ({contract}); not in promise",
        "cannot_verify_line": "{label}: Could not verify",
        "warning_line": "{indicator} ({fact}): check this sign, it is not proof. Source: {source} ({url})",
        "rule_line": "{rule_id}: Contract says {contract_says}; published rule says {rule_says}. Source: {source} ({url})",
        "facts": {
            "basic_pay": "Basic pay",
            "allowances": "Allowances",
            "total_pay": "Total pay",
            "daily_hours": "Hours",
            "days_off": "Days off",
            "job_title": "Job title",
            "contract_length_months": "Contract length",
            "probation_days": "Probation period",
            "recruitment_fees_paid_by": "Who pays recruitment fees",
            "passport_kept_by_employer": "Employer keeps passport",
            "deductions_permitted": "Pay deductions",
        },
        "values": {
            "employer": "Employer",
            "worker": "Worker",
            "shared": "Shared between worker and employer",
            "recruiter": "Recruiter",
            "none": "No one",
            "conditional": "Only in some cases",
            "free_housing": "Free housing",
            "as_labour_law_allows": "Allowed as labour law permits",
            "yes": "Yes",
            "no": "No",
            "true": "Yes",
            "false": "No",
        },
        "units": {
            "money_month": "{amount} {currency}/month",
            "money_year": "{amount} {currency}/year",
            "hours/day": "{amount} hours/day",
            "hours/week": "{amount} hours/week",
            "days/week": "{amount} days/week",
            "days/week_one": "{amount} day/week",
            "working days/week": "{amount} working days/week",
            "working days/week_one": "{amount} working day/week",
            "months": "{amount} months",
            "months_one": "{amount} month",
            "days": "{amount} days",
            "days_one": "{amount} day",
        },
        "indicators": {
            "deception": "Deception",
            "retention_of_identity_documents": "Retention of identity documents",
            "withholding_of_wages": "Withholding of wages",
            "debt_bondage": "Debt bondage",
            "excessive_overtime": "Excessive overtime",
        },
        "next_steps": [
            "Before you sign or travel, ask the recruiter or employer to explain each changed or missing item in writing.",
            "Keep copies of both the job promise and the contract, and share this summary with a trusted helper or family member.",
            "Verify that any recruiting agent is registered on eMigrate before paying money or handing over documents.",
        ],
        "contacts": [
            {
                "name": "Helpline for Indian workers abroad (Ministry of External Affairs)",
                "description": "Free from India, 24x7, in Hindi and 10 other languages.",
                "phone": _HELPLINE_TOLL_FREE,
                "overseas_phone": _HELPLINE_OVERSEAS,
                "url": None,
                "source_url": _MEA_OVERVIEW_URL,
            },
            {
                "name": "MADAD portal",
                "description": "Consular grievance portal for workers who are already abroad.",
                "phone": None,
                "overseas_phone": None,
                "url": _MADAD_URL,
                "source_url": _MADAD_URL,
            },
            {
                "name": "eMigrate portal",
                "description": "Check registered recruiting agents or file a complaint.",
                "phone": None,
                "overseas_phone": None,
                "url": _EMIGRATE_URL,
                "source_url": _EMIGRATE_URL,
            },
        ],
        "mea_source_title": "Ministry of External Affairs overview of overseas employment (21-04-2026)",
        "madad_source_title": "MADAD consular grievance portal (MEA)",
        "emigrate_source_title": "eMigrate portal (MEA)",
        "wa_more": "...and {count} more items in full summary.",
        "wa_helpline": "MEA Helpline (India toll-free): {toll_free} | Abroad: {overseas}",
        "wa_portals": "eMigrate: {emigrate} | MADAD: {madad}",
        "wa_count_line": "{label}: {count}",
    },
    "hi": {
        "title": "SameDeal — अनुबंध जाँच सारांश",  # REVIEW
        "invented": "काल्पनिक उदाहरण। कोई असली व्यक्ति, कंपनी या अनुबंध नहीं।",  # REVIEW
        "disclaimers": [
            "SameDeal दो दस्तावेज़ों के बीच का अंतर दिखाता है। यह कानूनी सलाह नहीं है।",  # REVIEW
            "कोई अंतर न मिलने का मतलब यह नहीं है कि अनुबंध सुरक्षित है।",  # REVIEW
        ],
        "clean_note": (
            "जिन बातों की तुलना हो सकी उनमें कोई अंतर नहीं मिला। "  # REVIEW
            "कोई अंतर न मिलने का मतलब यह नहीं है कि अनुबंध सुरक्षित है।"  # REVIEW
        ),
        "sections": {
            "changed": "वादे से बदला हुआ",  # REVIEW
            "missing_from_contract": "अनुबंध से गायब (वादा था, अनुबंध में नहीं)",  # REVIEW
            "not_mentioned": "किसी भी दस्तावेज़ में नहीं लिखा",  # REVIEW
            "contract_only": "सिर्फ़ अनुबंध में (वादे में नहीं था)",  # REVIEW
            "could_not_verify": "पुष्टि नहीं हो सकी (हम अंदाज़ा नहीं लगाते)",  # REVIEW
            "warning_signs": "जाँचने लायक चेतावनी संकेत (सबूत नहीं)",  # REVIEW
            "rule_differences": "प्रकाशित सरकारी नियमों से अंतर",  # REVIEW
            "next_steps": "आप आगे क्या कर सकते हैं",  # REVIEW
            "contacts": "भारत सरकार के आधिकारिक संपर्क (18 दिसंबर 2026 को जाँचे गए)",  # REVIEW
            "sources": "स्रोत",  # REVIEW
        },
        "direction": {
            "worse": "वादे से बुरा",  # REVIEW
            "better": "वादे से बेहतर",  # REVIEW
            "undetermined": "अलग है, पर कौन बेहतर है साफ़ नहीं",  # REVIEW
        },
        "not_written": "नहीं लिखा",  # REVIEW
        "could_not_verify_value": "पुष्टि नहीं हो सकी",  # REVIEW
        "unit_not_recorded": "इकाई दर्ज नहीं",  # REVIEW
        "promised_label": "वादा",  # REVIEW
        "contract_label": "अनुबंध",  # REVIEW
        "source_label": "स्रोत",  # REVIEW
        "rule_label": "प्रकाशित नियम",  # REVIEW
        "changed_line": "{label}: वादा {promised} -> अनुबंध {contract} ({direction})",  # REVIEW
        "changed_line_plain": "{label}: वादा {promised} -> अनुबंध {contract}",  # REVIEW
        "missing_line": "{label}: वादा {promised}; अनुबंध में नहीं लिखा",  # REVIEW
        "not_mentioned_line": "{label}: किसी भी दस्तावेज़ में नहीं लिखा",  # REVIEW
        "contract_only_line": "{label}: सिर्फ़ अनुबंध में ({contract}); वादे में नहीं था",  # REVIEW
        "cannot_verify_line": "{label}: पुष्टि नहीं हो सकी",  # REVIEW
        "warning_line": "{indicator} ({fact}): यह जाँचने लायक संकेत है, सबूत नहीं। स्रोत: {source} ({url})",  # REVIEW
        "rule_line": "{rule_id}: अनुबंध कहता है {contract_says}; प्रकाशित नियम कहता है {rule_says}। स्रोत: {source} ({url})",  # REVIEW
        "facts": {
            "basic_pay": "मूल वेतन",  # REVIEW
            "allowances": "भत्ते",  # REVIEW
            "total_pay": "कुल वेतन",  # REVIEW
            "daily_hours": "काम के घंटे",  # REVIEW
            "days_off": "छुट्टी के दिन",  # REVIEW
            "job_title": "काम",  # REVIEW
            "contract_length_months": "अनुबंध की अवधि",  # REVIEW
            "probation_days": "परीक्षण अवधि",  # REVIEW
            "recruitment_fees_paid_by": "भर्ती की फ़ीस कौन देगा",  # REVIEW
            "passport_kept_by_employer": "पासपोर्ट मालिक रखेगा",  # REVIEW
            "deductions_permitted": "वेतन से कटौती",  # REVIEW
        },
        "values": {
            "employer": "कंपनी",  # REVIEW
            "worker": "मज़दूर",  # REVIEW
            "shared": "मज़दूर और कंपनी दोनों",  # REVIEW
            "recruiter": "भर्ती एजेंट",  # REVIEW
            "none": "कोई नहीं",  # REVIEW
            "conditional": "सिर्फ़ कुछ हालात में",  # REVIEW
            "free_housing": "मुफ़्त रहने की जगह",  # REVIEW
            "as_labour_law_allows": "श्रम कानून के अनुसार कटौती हो सकती है",  # REVIEW
            "yes": "हाँ",  # REVIEW
            "no": "नहीं",  # REVIEW
            "true": "हाँ",  # REVIEW
            "false": "नहीं",  # REVIEW
        },
        "units": {
            "money_month": "{amount} {currency} हर महीने",  # REVIEW
            "money_year": "{amount} {currency} हर साल",  # REVIEW
            "hours/day": "रोज़ {amount} घंटे",  # REVIEW
            "hours/week": "हफ़्ते में {amount} घंटे",  # REVIEW
            "days/week": "हफ़्ते में {amount} दिन",  # REVIEW
            "working days/week": "हफ़्ते में {amount} काम के दिन",  # REVIEW
            "months": "{amount} महीने",  # REVIEW
            "days": "{amount} दिन",  # REVIEW
        },
        "indicators": {
            "deception": "धोखा",  # REVIEW
            "retention_of_identity_documents": "पहचान के दस्तावेज़ रोक लेना",  # REVIEW
            "withholding_of_wages": "वेतन रोकना",  # REVIEW
            "debt_bondage": "कर्ज़ में बँधुआपन",  # REVIEW
            "excessive_overtime": "बहुत ज़्यादा ओवरटाइम",  # REVIEW
        },
        "next_steps": [
            "दस्तावेज़ पर दस्तख़त करने या यात्रा करने से पहले, हर बदले या गायब हिस्से पर लिखित में जवाब माँगें।",  # REVIEW
            "वादे और अनुबंध दोनों की एक कॉपी रखें और यह सारांश किसी भरोसेमंद मददगार या परिवार को दिखाएँ।",  # REVIEW
            "पैसे देने या कागज़ देने से पहले ई-माइग्रेट (eMigrate) पोर्टल पर एजेंट का पंजीकरण जाँचें।",  # REVIEW
        ],
        "contacts": [
            {
                "name": "विदेश में भारतीय कामगारों की हेल्पलाइन (विदेश मंत्रालय)",  # REVIEW
                "description": "भारत से मुफ़्त, किसी भी समय, हिंदी और 10 अन्य भाषाओं में।",  # REVIEW
                "phone": _HELPLINE_TOLL_FREE,
                "overseas_phone": _HELPLINE_OVERSEAS,
                "url": None,
                "source_url": _MEA_OVERVIEW_URL,
            },
            {
                "name": "मदद (MADAD) पोर्टल",  # REVIEW
                "description": "जो पहले से विदेश में हैं उनके लिए दूतावास में शिकायत दर्ज करने का पोर्टल।",  # REVIEW
                "phone": None,
                "overseas_phone": None,
                "url": _MADAD_URL,
                "source_url": _MADAD_URL,
            },
            {
                "name": "ई-माइग्रेट (eMigrate) पोर्टल",  # REVIEW
                "description": "पंजीकृत भर्ती एजेंट की जाँच करें या शिकायत दर्ज करें।",  # REVIEW
                "phone": None,
                "overseas_phone": None,
                "url": _EMIGRATE_URL,
                "source_url": _EMIGRATE_URL,
            },
        ],
        "mea_source_title": "विदेश रोजगार पर विदेश मंत्रालय की जानकारी (21-04-2026)",  # REVIEW
        "madad_source_title": "मदद (MADAD) पोर्टल (विदेश मंत्रालय)",  # REVIEW
        "emigrate_source_title": "ई-माइग्रेट (eMigrate) पोर्टल (विदेश मंत्रालय)",  # REVIEW
        "wa_more": "...और पूरे सारांश में {count} और बातें हैं।",  # REVIEW
        "wa_helpline": "विदेश मंत्रालय हेल्पलाइन (भारत से टोल-फ़्री): {toll_free} | विदेश से: {overseas}",  # REVIEW
        "wa_portals": "eMigrate: {emigrate} | MADAD: {madad}",  # REVIEW
        "wa_count_line": "{label}: {count}",  # REVIEW
    },
}


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _format_number(value: int | float | Decimal | str) -> str:
    raw = str(value).strip().translate(_ARABIC_DIGITS).replace(",", "")
    try:
        dec = Decimal(raw)
        if not dec.is_finite():
            return _one_line(str(value))
        if dec == dec.to_integral_value():
            return f"{int(dec):,}"
        return f"{dec:,.2f}".rstrip("0").rstrip(".")
    except (InvalidOperation, ValueError):
        return _one_line(str(value))


def _is_one(formatted: str) -> bool:
    return formatted == "1"


def _format_fact_value(fact: Fact, lang: ReceiptLanguage) -> str:
    s = _STRINGS[lang]
    values = s["values"]  # type: ignore[assignment]
    units = s["units"]  # type: ignore[assignment]

    if fact["status"] == "not_stated":
        return str(s["not_written"])
    if fact["status"] == "cannot_verify":
        return str(s["could_not_verify_value"])

    value = fact["value"]
    unit = _one_line(fact["unit"] or "")

    if value is None:
        return str(s["could_not_verify_value"])
    if isinstance(value, bool):
        return values["yes"] if value else values["no"]
    if isinstance(value, str):
        cleaned = _one_line(value)
        if is_free_housing(cleaned):
            return values["free_housing"]
        key = cleaned.lower()
        if key in values:
            return values[key]
        amount = _format_number(cleaned)
        if not unit:
            if fact["fact"] in _NUMERIC_FACTS:
                return f"{amount} ({s['unit_not_recorded']})"
            return cleaned
    elif isinstance(value, (int, float, Decimal)):
        amount = _format_number(value)
    else:
        amount = _one_line(str(value))

    if not unit:
        if fact["fact"] in _NUMERIC_FACTS:
            return f"{amount} ({s['unit_not_recorded']})"
        return amount

    money = _MONEY_RE.fullmatch(unit)
    if money:
        currency, period = money.group(1).upper(), money.group(2).lower()
        template = units["money_month"] if period == "month" else units["money_year"]
        return template.format(amount=amount, currency=currency)

    unit_key = unit.lower()
    if _is_one(amount) and f"{unit_key}_one" in units:
        return units[f"{unit_key}_one"].format(amount=amount)
    if unit_key in units:
        return units[unit_key].format(amount=amount)

    return f"{amount} {unit}"


def _valid_source(title: object, url: object) -> tuple[str, str] | None:
    if not isinstance(title, str) or not isinstance(url, str):
        return None
    clean_title = title.strip()
    clean_url = url.strip()
    if not clean_title or not _HTTP_URL_RE.match(clean_url):
        return None
    return clean_title, clean_url


def _sorted_facts(facts: list[ComparedFact]) -> list[ComparedFact]:
    return sorted(facts, key=lambda row: _FACT_RANK.get(row["fact"], len(FACT_PRIORITY)))


def _build_whatsapp_text(
    lang: ReceiptLanguage,
    *,
    invented_notice: str | None,
    disclaimers: list[str],
    clean_note: str | None,
    changed: list[ReceiptFactLine],
    missing_from_contract: list[ReceiptFactLine],
    not_mentioned: list[ReceiptFactLine],
    contract_only: list[ReceiptFactLine],
    could_not_verify: list[ReceiptFactLine],
    warning_signs: list[ReceiptWarningLine],
    rule_differences: list[ReceiptRuleLine],
) -> str:
    s = _STRINGS[lang]
    sections = s["sections"]  # type: ignore[assignment]
    lines: list[str] = [str(s["title"])]
    if invented_notice:
        lines.append(invented_notice)
    lines.extend(disclaimers)

    if clean_note:
        lines.append("")
        lines.append(clean_note)

    if changed:
        lines.append("")
        lines.append(f"{sections['changed']}:")
        for item in changed[:6]:
            lines.append(f"- {item['text']}")
        if len(changed) > 6:
            lines.append(str(s["wa_more"]).format(count=len(changed) - 6))

    if warning_signs:
        lines.append("")
        lines.append(f"{sections['warning_signs']}:")
        for item in warning_signs[:5]:
            lines.append(
                f"- {item['indicator_name']} ({item['fact_label']}): {item['source_title']} ({item['source_url']})"
            )
        if len(warning_signs) > 5:
            lines.append(str(s["wa_more"]).format(count=len(warning_signs) - 5))

    if rule_differences:
        lines.append("")
        lines.append(f"{sections['rule_differences']}:")
        for item in rule_differences[:5]:
            lines.append(
                f"- {item['rule_id']}: {item['contract_says']} / {s['rule_label']}: {item['rule_says']} "
                f"— {item['source_title']} ({item['source_url']})"
            )
        if len(rule_differences) > 5:
            lines.append(str(s["wa_more"]).format(count=len(rule_differences) - 5))

    if missing_from_contract:
        lines.append("")
        lines.append(f"{sections['missing_from_contract']}: {len(missing_from_contract)}")
        for item in missing_from_contract[:4]:
            lines.append(f"- {item['label']}")
        if len(missing_from_contract) > 4:
            lines.append(str(s["wa_more"]).format(count=len(missing_from_contract) - 4))

    if could_not_verify:
        lines.append("")
        lines.append(f"{sections['could_not_verify']}: {len(could_not_verify)}")
        for item in could_not_verify[:4]:
            lines.append(f"- {item['label']}")
        if len(could_not_verify) > 4:
            lines.append(str(s["wa_more"]).format(count=len(could_not_verify) - 4))

    if not_mentioned:
        lines.append("")
        lines.append(str(s["wa_count_line"]).format(label=sections["not_mentioned"], count=len(not_mentioned)))
    if contract_only:
        lines.append(str(s["wa_count_line"]).format(label=sections["contract_only"], count=len(contract_only)))

    lines.append("")
    lines.append(
        str(s["wa_helpline"]).format(toll_free=_HELPLINE_TOLL_FREE, overseas=_HELPLINE_OVERSEAS)
    )
    lines.append(str(s["wa_portals"]).format(emigrate=_EMIGRATE_URL, madad=_MADAD_URL))
    return "\n".join(lines)


def build_receipt(result: CheckResult, lang: ReceiptLanguage = "en") -> Receipt:
    """Build a structured English or Hindi worker summary from a CheckResult."""
    if lang not in ("en", "hi"):
        raise ValueError(f"Unsupported receipt language: {lang!r}")

    s = _STRINGS[lang]
    fact_labels = s["facts"]  # type: ignore[assignment]
    direction_labels = s["direction"]  # type: ignore[assignment]
    indicator_labels = s["indicators"]  # type: ignore[assignment]

    changed: list[ReceiptFactLine] = []
    missing_from_contract: list[ReceiptFactLine] = []
    not_mentioned: list[ReceiptFactLine] = []
    contract_only: list[ReceiptFactLine] = []
    could_not_verify: list[ReceiptFactLine] = []

    for row in _sorted_facts(result.get("facts", [])):
        name = row["fact"]
        label = fact_labels.get(name, name)
        promised = _format_fact_value(row["promise"], lang)
        contract = _format_fact_value(row["contract"], lang)
        status = row["status"]

        if status == "changed":
            direction = row.get("change_direction")
            if direction in direction_labels:
                text = str(s["changed_line"]).format(
                    label=label,
                    promised=promised,
                    contract=contract,
                    direction=direction_labels[direction],
                )
            else:
                text = str(s["changed_line_plain"]).format(
                    label=label,
                    promised=promised,
                    contract=contract,
                )
            changed.append({
                "fact": name,
                "label": label,
                "promised": promised,
                "contract": contract,
                "direction": direction,
                "text": text,
            })
        elif status == "missing":
            p_status = row["promise"]["status"]
            c_status = row["contract"]["status"]
            if p_status == "read" and c_status == "not_stated":
                missing_from_contract.append({
                    "fact": name,
                    "label": label,
                    "promised": promised,
                    "contract": contract,
                    "direction": None,
                    "text": str(s["missing_line"]).format(label=label, promised=promised),
                })
            elif p_status == "not_stated" and c_status == "read":
                contract_only.append({
                    "fact": name,
                    "label": label,
                    "promised": promised,
                    "contract": contract,
                    "direction": None,
                    "text": str(s["contract_only_line"]).format(label=label, contract=contract),
                })
            else:
                not_mentioned.append({
                    "fact": name,
                    "label": label,
                    "promised": promised,
                    "contract": contract,
                    "direction": None,
                    "text": str(s["not_mentioned_line"]).format(label=label),
                })
        elif status == "cannot_verify":
            could_not_verify.append({
                "fact": name,
                "label": label,
                "promised": promised,
                "contract": contract,
                "direction": None,
                "text": str(s["cannot_verify_line"]).format(label=label),
            })

    warning_signs: list[ReceiptWarningLine] = []
    seen_sources: dict[str, str] = {}

    def _add_source(title: str, url: str) -> None:
        if url not in seen_sources:
            seen_sources[url] = title

    raw_warnings: list[WarningSign] = result.get("warnings", [])
    for w in sorted(raw_warnings, key=lambda item: _FACT_RANK.get(item["fact"], len(FACT_PRIORITY))):
        indicator = w.get("indicator")
        src = w.get("source")
        if indicator is None or src is None:
            continue
        checked = _valid_source(src.get("title"), src.get("url"))
        if checked is None:
            continue
        src_title, src_url = checked
        fact_label = fact_labels.get(w["fact"], w["fact"])
        ind_name = indicator_labels.get(indicator, indicator)
        warning_signs.append({
            "fact": w["fact"],
            "fact_label": fact_label,
            "indicator": indicator,
            "indicator_name": ind_name,
            "text": str(s["warning_line"]).format(
                indicator=ind_name,
                fact=fact_label,
                source=src_title,
                url=src_url,
            ),
            "source_title": src_title,
            "source_url": src_url,
        })
        _add_source(src_title, src_url)

    rule_differences: list[ReceiptRuleLine] = []
    raw_rules: list[RuleFlag] = result.get("rule_flags", [])
    for rule in sorted(raw_rules, key=lambda item: _FACT_RANK.get(item.get("fact", ""), len(FACT_PRIORITY))):  # type: ignore[arg-type]
        if rule.get("status") != "differs_from_rule":
            continue
        src = rule.get("source")
        if src is None:
            continue
        checked = _valid_source(src.get("title"), src.get("url"))
        if checked is None:
            continue
        src_title, src_url = checked
        contract_says = _one_line(rule["contract_says"])
        rule_says = _one_line(rule["rule_says"]).rstrip(".")
        rule_differences.append({
            "rule_id": _one_line(rule["rule_id"]),
            "fact": rule["fact"],
            "contract_says": contract_says,
            "rule_says": rule_says,
            "text": str(s["rule_line"]).format(
                rule_id=_one_line(rule["rule_id"]),
                contract_says=contract_says,
                rule_says=rule_says,
                source=src_title,
                url=src_url,
            ),
            "source_title": src_title,
            "source_url": src_url,
        })
        _add_source(src_title, src_url)

    _add_source(str(s["mea_source_title"]), _MEA_OVERVIEW_URL)
    _add_source(str(s["madad_source_title"]), _MADAD_URL)
    _add_source(str(s["emigrate_source_title"]), _EMIGRATE_URL)

    invented_notice = str(s["invented"]) if result.get("invented") else None
    disclaimers = list(s["disclaimers"])  # type: ignore[arg-type]
    is_clean = not (changed or missing_from_contract or could_not_verify or warning_signs or rule_differences)
    clean_note = str(s["clean_note"]) if is_clean else None

    contacts = [dict(c) for c in s["contacts"]]  # type: ignore[union-attr]
    next_steps = list(s["next_steps"])  # type: ignore[arg-type]
    sources: list[ReceiptSource] = [{"title": title, "url": url} for url, title in seen_sources.items()]

    whatsapp_text = _build_whatsapp_text(
        lang,
        invented_notice=invented_notice,
        disclaimers=disclaimers,
        clean_note=clean_note,
        changed=changed,
        missing_from_contract=missing_from_contract,
        not_mentioned=not_mentioned,
        contract_only=contract_only,
        could_not_verify=could_not_verify,
        warning_signs=warning_signs,
        rule_differences=rule_differences,
    )

    return {
        "language": lang,
        "title": str(s["title"]),
        "invented_notice": invented_notice,
        "disclaimers": disclaimers,
        "clean_note": clean_note,
        "changed": changed,
        "missing_from_contract": missing_from_contract,
        "not_mentioned": not_mentioned,
        "contract_only": contract_only,
        "could_not_verify": could_not_verify,
        "warning_signs": warning_signs,
        "rule_differences": rule_differences,
        "next_steps": next_steps,
        "contacts": contacts,
        "sources": sources,
        "whatsapp_text": whatsapp_text,
    }
