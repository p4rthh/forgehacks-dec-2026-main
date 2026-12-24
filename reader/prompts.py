"""Structured extraction prompts for contracts and WhatsApp/poster job promises."""

from __future__ import annotations

from reader.schema import FACT_NAMES, RECRUITER_FACT_NAMES, ReadMode

_RECRUITER_RULES = f"""Also extract these 3 recruiter facts (with the same grounding rules). Always include all three: status="not_stated" if the document does not state it, status="cannot_verify" if it is written but cannot be read:
{", ".join(RECRUITER_FACT_NAMES)}
- recruiting_agent_name: the Indian recruiting agency named on the contract or promise. Copy verbatim (do not invent or normalize). unit=null.
- recruiting_agent_license: its registration or licence number as printed (e.g. eMigrate / Protector General of Emigrants registration number). Copy it EXACTLY as written — do NOT "fix" its format or drop letters/slashes/punctuation. unit=null.
- recruitment_fee_amount: numeric amount the worker is asked to pay to the agent or employer, with currency as unit (e.g. "INR", "SAR", "AED", "QAR", "KWD", "OMR", "BHD", "USD" — without "/month"). Convert words, Devanagari digits, or Arabic-Indic digits to a standard number in value while keeping source_text verbatim.
  - For job promises (WhatsApp/screenshot/poster):
    * If the promise explicitly says there is NO fee / "free visa" / "zero fee" / "फ्री वीज़ा" / "कोई फीस नहीं" / "koi fees nahi" / "company pays all visa & agent fees" with NO other worker-paid fee or carve-out, return status="read", value=0, unit=null (or the printed currency if written alongside 0, e.g. "INR 0" -> unit="INR").
    * If the promise is silent about fees, return status="not_stated", value=null, unit=null.
    * Trap: "free visa, but pay INR 15,000 for medical and ticket" (or "medical/ticket extra") is NOT zero fee! If a numeric charge is stated for medical/ticket/service/processing, extract that amount and currency; if no amount is stated for those extra worker-paid items, return status="cannot_verify" (never 0).
    * Preserve fee ranges (e.g. "50000-60000") and approximate qualifiers (e.g. "approx 70000") — never pick one end or drop "approx"."""

_BASE_RULES = f"""Extract these exact 11 employment-contract facts as JSON:
{", ".join(FACT_NAMES)}

Strict grounding rules:
1. Never guess or infer an unstated fact. If a fact is not explicitly written in its own clause, return status="not_stated", value=null, unit=null, source_text=null.
2. Every fact with status="read" MUST include source_text containing the exact verbatim quote from the document (in the document's wording), including any number you extracted.
3. Never extract job_title from a document header or title (e.g. "Unified Employment Contract"). Set from_header=true if only a header exists, or omit it as not_stated. Translate job_title into concise English (e.g. "AC Technician", "Driver") while keeping source_text verbatim in the original language.
4. For deductions_permitted: if the contract only permits conditional deductions (such as repaying a documented loan or proven property damage) and prohibits general deductions, set conditional_only=true and status="read".
5. Convert Arabic-Indic digits (٠-٩) to standard digits in value, but keep source_text verbatim.
6. Preserve explicit schedule units without dividing weekly totals:
   - If working hours are stated per day, report daily_hours with unit "hours/day".
   - If working hours are stated as a weekly total (even when working days are also stated, e.g. "48 hours over 6 working days"), preserve the explicit weekly total as daily_hours with unit "hours/week" (e.g. value=48, unit="hours/week"). Never divide weekly hours by working days.
   - For days_off: if days off per week are stated, report unit "days/week". If working days per week are stated instead (e.g. "6 working days per week"), report the working-day count with unit "working days/week" (e.g. value=6, unit="working days/week").
7. Use exact canonical unit strings:
   - basic_pay, allowances, total_pay: "SAR/month", "AED/month", "QAR/month", "KWD/month", "OMR/month", "BHD/month", "INR/month", or "USD/month"
   - daily_hours: "hours/day" or "hours/week"
   - days_off: "days/week" or "working days/week"
   - contract_length_months: "months"
   - probation_days: "days"
   - job_title, recruitment_fees_paid_by, passport_kept_by_employer, deductions_permitted: null
8. For boolean facts (passport_kept_by_employer, deductions_permitted), return true or false (unless conditional_only=true).
9. For recruitment_fees_paid_by, return "employer", "worker", or "shared"."""

_PROMISE_RULES = f"""Extract these exact 11 job-promise facts from the WhatsApp message, chat screenshot, or poster as JSON:
{", ".join(FACT_NAMES)}

Strict promise grounding rules:
1. Never guess or invent an unstated fact. If a fact is not explicitly stated, return status="not_stated", value=null, unit=null, source_text=null.
2. Vague claims with no concrete figure (e.g. "good salary", "best company", "handsome package", "accha pagar") MUST return status="not_stated", value=null — never turn vague words into a number.
3. Every fact with status="read" MUST include source_text with the exact verbatim quote from the message or poster.
4. Hinglish & Devanagari numbers: convert Devanagari digits (१५०० -> 1500), k-shorthand (1.5k -> 1500), and Hinglish number words ("dedh hazaar" -> 1500, "do hazaar" -> 2000, "assi hazaar" -> 80000) into standard numbers in value, while keeping source_text verbatim.
5. Ranges: if a number is a range (e.g. "1500-1800 riyal"), keep BOTH ends as string "1500-1800" — never pick just one endpoint.
6. Approximate figures: if qualified with "approx", "around", "about", "~", or "lagbhag" (e.g. "approx 1500 riyal"), return "approx 1500" — never strip the qualifier.
7. Non-cash & schedule phrasing:
   - "free food & stay", "free food and accommodation", or "khana rehna free" -> allowances value="free housing", unit=null.
   - "duty 8 hr" or "8 hrs duty" -> daily_hours value=8, unit="hours/day".
   - "overtime extra" -> do NOT add it to daily_hours or allowances.
8. Dual currencies: when an INR equivalent is shown beside a Gulf currency (e.g. "1500 SAR (Rs 35,000)"), extract ONLY the primary Gulf amount and unit ("SAR/month"), not the INR conversion.
9. Fees paid by worker: phrases like "fees 80,000 lagega" or "visa charge 65k dena hoga" -> recruitment_fees_paid_by value="worker", unit=null. Phrases like "no agent fee, company pays" -> value="employer".
10. Ignore chat noise (emojis, timestamps, "Forwarded" labels, message separators) while keeping the relevant message line verbatim in source_text.
11. Translate job_title into concise English (e.g. "AC Technician", "Driver"). Use canonical units ("SAR/month", "AED/month", "QAR/month", "KWD/month", "OMR/month", "BHD/month", "hours/day", "hours/week", "days/week", "working days/week", "months", "days", or null)."""

_JSON_CONTRACT = """Return a JSON object with key "facts" mapping each fact name to:
{
  "status": "read" | "not_stated" | "cannot_verify",
  "value": number | string | boolean | null,
  "unit": string | null,
  "source_text": string | null,
  "page": integer | null,
  "from_header": boolean,
  "conditional_only": boolean
}"""


def build_extraction_prompt(mode: ReadMode, language_hint: str = "ar") -> str:
    """Build the prompt for either direct-original reading or translate-then-extract reading."""
    if mode == "direct_original":
        mode_instruction = (
            f"Read the attached document page images directly in their original language (hint: {language_hint}). "
            "Do NOT translate first; extract the 11 facts straight from the original clauses."
        )
    else:
        mode_instruction = (
            f"First translate every clause in the attached document page images (hint: {language_hint}) into English internally, "
            "then extract the 11 facts from your English translation while quoting the matching original source_text."
        )

    return f"{mode_instruction}\n\n{_BASE_RULES}\n\n{_RECRUITER_RULES}\n\n{_JSON_CONTRACT}"


def build_promise_extraction_prompt(mode: ReadMode, language_hint: str = "en") -> str:
    """Build the prompt for reading a WhatsApp text, chat screenshot, or job poster promise."""
    if mode == "direct_original":
        mode_instruction = (
            f"Read the attached job promise directly in its original wording (hint: {language_hint}, which may mix English, Hindi, or Hinglish). "
            "Do NOT translate first; extract the 11 facts straight from the message or poster."
        )
    else:
        mode_instruction = (
            f"First normalize and translate the attached job promise (hint: {language_hint}, including Hindi/Hinglish terms) into clear English internally, "
            "then extract the 11 facts while quoting the exact original source_text."
        )

    return f"{mode_instruction}\n\n{_PROMISE_RULES}\n\n{_RECRUITER_RULES}\n\n{_JSON_CONTRACT}"
