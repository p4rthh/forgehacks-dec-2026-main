"""Plain-code India-to-Gulf corridor rule checks backed by published official sources."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any

from api.formats import ComparedFact, DocumentReading, Fact, RecruiterFact, RuleFlag, RuleSource
from engine.compare import _boolean, _money, _number, _read, fee_payer, normalized_job_title, passport_retained, worker_pays_fee

RULES_PATH = Path(__file__).resolve().with_name("corridor_rules.json")

CURRENCY_TO_COUNTRY: dict[str, str] = {
    "SAR": "SA",
    "AED": "AE",
    "QAR": "QA",
    "KWD": "KW",
    "OMR": "OM",
}

_ROLE_ALIASES: dict[str, str] = {
    "general laborer": "general labour",
    "ordinary laborer": "ordinary labour",
    "construction laborer": "construction labour",
    "agricultural laborer": "agricultural labour",
    "agriculture labour": "agricultural labour",
    "agriculture laborer": "agricultural labour",
    "cleaning labor": "cleaner",
    "cleaning labour": "cleaner",
    "laborer": "labourer",
    "labor": "labourer",
    "labour": "labourer",
    "general helper": "helper",
    "construction helper": "helper",
    "site helper": "helper",
    "a c technician": "air conditioning technician",
    "ac tech": "air conditioning technician",
    "housemaid": "domestic worker",
    "housekeeper": "domestic worker",
    "domestic servant": "domestic helper",
    "male servant": "domestic helper",
    "gardeners": "gardener",
    "masons": "mason",
    "carpenters": "carpenter",
    "steel fixers": "steel fixer",
    "tailors": "tailor",
    "female tailor": "tailor",
    "plumbers": "plumber",
    "mechanics": "mechanic",
    "cooks": "cook",
    "waiters": "waiter",
    "stewards": "steward",
    "supervisors": "supervisor",
    "electricians": "electrician",
    "drivers": "driver",
    "nurses": "nurse",
    "nurse m f": "nurse",
    "heavy equipment operators": "heavy equipment operator",
    "crane operators": "crane operator",
    "clerk typist": "clerk",
}


def load_rules(path: Path = RULES_PATH) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data["rules"])


def _rule_source(rule: dict[str, Any]) -> RuleSource:
    src = rule["source"]
    return {
        "title": str(src["title"]),
        "url": str(src["url"]),
        "quote": str(src["quote"]),
        "checked_date": str(rule["checked_date"]),
    }


def _flag(
    rule: dict[str, Any],
    *,
    fact: str,
    status: str,
    contract_says: str,
    summary: str,
) -> RuleFlag:
    return {
        "rule_id": str(rule["id"]),
        "country": str(rule["country"]),
        "fact": fact,
        "status": status,  # type: ignore[typeddict-item]
        "contract_says": contract_says,
        "rule_says": str(rule["rule_says"]),
        "summary": summary,
        "source": _rule_source(rule),
    }


def _infer_country(
    compared: dict[str, ComparedFact],
    promise: DocumentReading | None,
    contract: DocumentReading | None,
) -> str | None:
    candidates: list[Fact] = []
    for side in ("contract", "promise"):
        for fact_name in ("basic_pay", "total_pay", "allowances"):
            row = compared.get(fact_name)
            if row is not None:
                candidates.append(row[side])  # type: ignore[literal-required]
    for doc in (contract, promise):
        if doc is None:
            continue
        for item in doc.get("facts", []):
            if item.get("fact") in ("basic_pay", "total_pay", "allowances"):
                candidates.append(item)

    for fact in candidates:
        if not _read(fact):
            continue
        parsed = _money(fact)
        if parsed is not None:
            country = CURRENCY_TO_COUNTRY.get(parsed[1])
            if country is not None:
                return country
    return None


def _extract_optional_fact(
    name: str,
    promise: DocumentReading | None,
    contract: DocumentReading | None,
) -> tuple[Fact | None, Fact | None]:
    def _find(doc: DocumentReading | None) -> Fact | None:
        if doc is None:
            return None
        for item in doc.get("facts", []):
            if item.get("fact") == name:
                return item
        return None

    return _find(promise), _find(contract)


def _format_amount(value: Decimal, currency: str) -> str:
    text = f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{text} {currency}"


_RANGE_RE = re.compile(r"^\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(?:-|–|—|to)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*$", re.IGNORECASE)
_APPROX_RE = re.compile(r"^\s*(?:approx\.?|approximately|~|about|around)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*$", re.IGNORECASE)


def _parse_fee_amount(fact: Fact | RecruiterFact) -> tuple[str, Decimal | None, Decimal | None, str | None, str]:
    """Classify a read recruitment_fee_amount fact into exact / zero / range / approx / unparseable."""
    value = fact["value"]
    unit = (fact["unit"] or "").strip().upper()
    currency_match = re.search(r"\b([A-Z]{3})\b", unit)
    currency = currency_match.group(1) if currency_match else (unit or None)

    num = _number(value)
    if num is not None:
        if num == 0 and currency is None:
            return "exact", Decimal(0), Decimal(0), None, "0 (no fee)"
        if currency is None:
            return "unparseable", None, None, None, str(value)
        return "exact", num, num, currency, _format_amount(num, currency)

    if isinstance(value, str):
        raw = value.strip()
        m_range = _RANGE_RE.match(raw)
        if m_range:
            lo = Decimal(m_range.group(1).replace(",", ""))
            hi = Decimal(m_range.group(2).replace(",", ""))
            if lo > hi:
                lo, hi = hi, lo
            label = f"{_format_amount(lo, currency)}–{_format_amount(hi, currency)}" if currency else f"{lo}–{hi}"
            return "range", lo, hi, currency, label
        m_approx = _APPROX_RE.match(raw)
        if m_approx:
            est = Decimal(m_approx.group(1).replace(",", ""))
            label = f"approx {_format_amount(est, currency)}" if currency else f"approx {est}"
            return "approx", est, est, currency, label
        return "unparseable", None, None, currency, raw

    return "unparseable", None, None, currency, str(value)


def _check_max_amount(
    rule: dict[str, Any],
    promise: DocumentReading | None,
    contract: DocumentReading | None,
) -> RuleFlag:
    fact_name = rule["facts"][0]
    limit = rule["limit"]
    cap = Decimal(str(limit["amount"]))
    cap_currency = str(limit["currency"]).upper()

    promise_fact, contract_fact = _extract_optional_fact(fact_name, promise, contract)
    present: list[tuple[str, Fact]] = []
    if contract_fact is not None:
        present.append(("contract", contract_fact))
    if promise_fact is not None:
        present.append(("promise", promise_fact))
    if not present:
        return _flag(
            rule,
            fact=fact_name,
            status="cannot_check",
            contract_says="not stated",
            summary="Cannot check against the published rule because the fee amount is not stated.",
        )

    if any(f["status"] == "cannot_verify" for _, f in present):
        return _flag(
            rule,
            fact=fact_name,
            status="cannot_check",
            contract_says="cannot verify",
            summary="Cannot check against the published rule because the two readings did not agree on the fee amount.",
        )

    checked_pass: list[tuple[str, str]] = []
    exceeded: list[tuple[str, str, Decimal]] = []
    uncertain: list[tuple[str, str, str]] = []
    saw_read = False

    for side, f in present:
        if not _read(f):
            continue
        saw_read = True
        kind, lo, hi, currency, label = _parse_fee_amount(f)
        if kind == "exact" and lo == 0 and currency is None:
            checked_pass.append((side, label))
            continue
        if currency is None:
            uncertain.append((side, label, "missing currency"))
            continue
        if currency != cap_currency:
            uncertain.append((side, f"{label}" if currency in label else f"{label} {currency}", f"not in {cap_currency}"))
            continue
        if kind == "exact" and hi is not None:
            if hi > cap:
                exceeded.append((side, label, hi))
            else:
                checked_pass.append((side, label))
        elif kind == "range" and lo is not None and hi is not None:
            if lo > cap:
                exceeded.append((side, label, lo))
            elif hi <= cap:
                checked_pass.append((side, label))
            else:
                uncertain.append((side, label, "range spans the published cap"))
        elif kind == "approx" and hi is not None:
            if hi > cap:
                exceeded.append((side, label, hi))
            else:
                uncertain.append((side, label, "approximate figure"))
        else:
            uncertain.append((side, label, "unparseable amount"))

    if not saw_read:
        return _flag(
            rule,
            fact=fact_name,
            status="cannot_check",
            contract_says="not stated",
            summary="Cannot check against the published rule because the fee amount is not stated.",
        )

    if exceeded:
        side, label, _ = max(exceeded, key=lambda row: row[2])
        return _flag(
            rule,
            fact=fact_name,
            status="differs_from_rule",
            contract_says=f"{label} ({side})",
            summary=f"Differs from the published rule: {label} ({side}) exceeds the published cap of {_format_amount(cap, cap_currency)}.",
        )

    if uncertain:
        side, label, reason = uncertain[0]
        return _flag(
            rule,
            fact=fact_name,
            status="cannot_check",
            contract_says=f"{label} ({side})",
            summary=f"Cannot check against the published rule because {label} ({side}) has {reason}.",
        )

    side, label = checked_pass[0]
    if len(checked_pass) > 1:
        label_all = "; ".join(f"{lbl} ({sd})" for sd, lbl in checked_pass)
        return _flag(
            rule,
            fact=fact_name,
            status="within_published_rule",
            contract_says=label_all,
            summary=f"Within the published rule: {label_all} does not exceed {_format_amount(cap, cap_currency)}.",
        )
    return _flag(
        rule,
        fact=fact_name,
        status="within_published_rule",
        contract_says=f"{label} ({side})",
        summary=f"Within the published rule: {label} ({side}) does not exceed {_format_amount(cap, cap_currency)}.",
    )


def _match_role_wage(title_fact: Fact, roles: dict[str, int]) -> tuple[str, int] | None:
    norm = normalized_job_title(title_fact)
    if not norm:
        return None
    cleaned = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", norm.lower())).strip()
    canonical = _ROLE_ALIASES.get(cleaned, cleaned)
    if canonical in roles:
        return canonical, int(roles[canonical])
    return None


def _check_min_wage(rule: dict[str, Any], compared: dict[str, ComparedFact]) -> RuleFlag:
    limit = rule["limit"]
    currency = str(limit["currency"]).upper()
    roles: dict[str, int] = limit["roles"]

    title_row = compared.get("job_title")
    pay_row = compared.get("basic_pay")
    total_row = compared.get("total_pay")
    title_fact = title_row["contract"] if title_row is not None else None
    basic_fact = pay_row["contract"] if pay_row is not None else None
    total_fact = total_row["contract"] if total_row is not None else None

    if title_fact is None or title_fact["status"] != "read":
        state = "cannot verify" if (title_fact and title_fact["status"] == "cannot_verify") else "not stated"
        return _flag(
            rule,
            fact="basic_pay",
            status="cannot_check",
            contract_says=f"job title {state}",
            summary=f"Cannot check against the published wage table because the job title is {state}.",
        )

    matched = _match_role_wage(title_fact, roles)
    if matched is None:
        return _flag(
            rule,
            fact="basic_pay",
            status="cannot_check",
            contract_says=f"job title '{title_fact['value']}' not listed",
            summary="Cannot check against the published wage table because this job title does not match a listed category.",
        )
    role_name, min_wage = matched

    pay_fact = basic_fact
    fact_name = "basic_pay"
    if pay_fact is None or pay_fact["status"] == "not_stated":
        if total_fact is not None and total_fact["status"] != "not_stated":
            pay_fact = total_fact
            fact_name = "total_pay"

    if pay_fact is None or pay_fact["status"] != "read":
        state = "cannot verify" if (pay_fact and pay_fact["status"] == "cannot_verify") else "not stated"
        return _flag(
            rule,
            fact=fact_name,
            status="cannot_check",
            contract_says=state,
            summary=f"Cannot check against the published wage table because {fact_name.replace('_', ' ')} is {state}.",
        )

    money = _money(pay_fact)
    if money is None or money[1] != currency or money[2] != "month":
        return _flag(
            rule,
            fact=fact_name,
            status="cannot_check",
            contract_says=f"{pay_fact['value']} {pay_fact['unit'] or ''}".strip(),
            summary=f"Cannot check against the published wage table because pay is not stated in {currency}/month.",
        )

    amount = money[0]
    floor = Decimal(min_wage)
    formatted = f"{_format_amount(amount, currency)}/month"
    floor_text = f"{_format_amount(floor, currency)}/month"
    if amount < floor:
        return _flag(
            rule,
            fact=fact_name,
            status="differs_from_rule",
            contract_says=f"{formatted} ({role_name})",
            summary=f"Differs from the published rule: {formatted} is below the published 2025 referral wage of {floor_text} for {role_name}.",
        )
    return _flag(
        rule,
        fact=fact_name,
        status="within_published_rule",
        contract_says=f"{formatted} ({role_name})",
        summary=f"Within the published rule: {formatted} meets or exceeds the published 2025 referral wage of {floor_text} for {role_name}.",
    )


def _check_employer_pays_fees(rule: dict[str, Any], compared: dict[str, ComparedFact]) -> RuleFlag:
    fact_name = "recruitment_fees_paid_by"
    row = compared.get(fact_name)
    fact = row["contract"] if row is not None else None
    if fact is None or fact["status"] != "read":
        state = "cannot verify" if (fact and fact["status"] == "cannot_verify") else "not stated"
        return _flag(
            rule,
            fact=fact_name,
            status="cannot_check",
            contract_says=state,
            summary=f"Cannot check against the published rule because who pays recruitment fees is {state}.",
        )

    payer = fee_payer(fact)
    if worker_pays_fee(fact):
        label = "worker and employer share fees" if payer == "shared" else "worker pays recruitment fees"
        return _flag(
            rule,
            fact=fact_name,
            status="differs_from_rule",
            contract_says=label,
            summary="Differs from the published rule: the contract states the worker pays recruitment fees.",
        )
    if _read(fact) and payer in ("employer", "none", "recruiter"):
        return _flag(
            rule,
            fact=fact_name,
            status="within_published_rule",
            contract_says=str(fact["value"]),
            summary="Within the published rule: the contract does not place recruitment fees on the worker.",
        )
    return _flag(
        rule,
        fact=fact_name,
        status="cannot_check",
        contract_says=str(fact["value"]),
        summary="Cannot check against the published rule because the fee-payer wording could not be normalized.",
    )


def _check_passport_not_retained(rule: dict[str, Any], compared: dict[str, ComparedFact]) -> RuleFlag:
    fact_name = "passport_kept_by_employer"
    row = compared.get(fact_name)
    fact = row["contract"] if row is not None else None
    if fact is None or fact["status"] != "read":
        state = "cannot verify" if (fact and fact["status"] == "cannot_verify") else "not stated"
        return _flag(
            rule,
            fact=fact_name,
            status="cannot_check",
            contract_says=state,
            summary=f"Cannot check against the published rule because passport custody is {state}.",
        )

    if passport_retained(fact):
        return _flag(
            rule,
            fact=fact_name,
            status="differs_from_rule",
            contract_says="employer keeps passport",
            summary="Differs from the published rule: the contract states the employer keeps the worker's passport.",
        )
    if _read(fact) and _boolean(fact, "passport_kept_by_employer") is False:
        return _flag(
            rule,
            fact=fact_name,
            status="within_published_rule",
            contract_says="worker keeps passport",
            summary="Within the published rule: the contract does not state that the employer keeps the passport.",
        )
    return _flag(
        rule,
        fact=fact_name,
        status="cannot_check",
        contract_says=str(fact["value"]),
        summary="Cannot check against the published rule because the passport custody wording could not be normalized.",
    )


def corridor_rule_flags(
    comparisons: list[ComparedFact],
    *,
    promise: DocumentReading | None = None,
    contract: DocumentReading | None = None,
    country: str | None = None,
    rules: list[dict[str, Any]] | None = None,
) -> list[RuleFlag]:
    """Compare verified facts against published India-to-Gulf corridor rules."""
    compared = {row["fact"]: row for row in comparisons}
    dest = country.upper() if country else _infer_country(compared, promise, contract)
    active_rules = load_rules() if rules is None else rules

    flags: list[RuleFlag] = []
    for rule in active_rules:
        rule_country = str(rule["country"]).upper()
        if rule_country != "IN" and rule_country != dest:
            continue
        limit_type = rule["limit"]["type"]
        if limit_type == "max_amount":
            flags.append(_check_max_amount(rule, promise, contract))
        elif limit_type == "min_wage_by_role":
            flags.append(_check_min_wage(rule, compared))
        elif limit_type == "employer_pays_fees":
            flags.append(_check_employer_pays_fees(rule, compared))
        elif limit_type == "passport_not_retained":
            flags.append(_check_passport_not_retained(rule, compared))
    return flags
