"""Every word a brief can contain, in English and Hindi. No model writes brief text.

Each string is (English, Hindi). Every Hindi string is marked REVIEW until a
native Hindi speaker has checked it. Both languages must carry the same numbers.
"""

from __future__ import annotations

import math

Pair = tuple[str, str]

NOTICE: Pair = (
    "Draft for a support group helper to check, edit and approve. It is not legal advice and it "
    "does not judge any person or company. Finding no difference does not mean there is no problem.",
    "सहायता समूह के सहायक के लिए मसौदा, जिसे वह जाँचे, सुधारे और मंज़ूर करे। यह कानूनी सलाह नहीं है और "  # REVIEW
    "किसी व्यक्ति या कंपनी पर कोई फ़ैसला नहीं देता। कोई अंतर न मिलने का मतलब यह नहीं कि कोई समस्या नहीं है।",  # REVIEW
)
CASE_DATE: Pair = (
    "Case {case_id}, saved on {date}. These lines come from the saved comparison. The worker can still "
    "change a shared case and nothing in it is proven, so check the documents first.",
    "मामला {case_id}, {date} को सहेजा गया। ये पंक्तियाँ सहेजी गई तुलना से ली गई हैं। कामगार साझा मामले को "  # REVIEW
    "अब भी बदल सकता है और इसमें कुछ भी साबित नहीं है, इसलिए पहले दस्तावेज़ जाँचें।",  # REVIEW
)
INVENTED: Pair = (
    "Invented example. Not a real person, recruiter or contract.",
    "काल्पनिक उदाहरण। कोई असली व्यक्ति, भर्ती एजेंट या अनुबंध नहीं।",  # REVIEW
)

SECTIONS: dict[str, Pair] = {
    "summary": ("Summary", "सारांश"),  # REVIEW
    "key_changes": ("Key changes", "मुख्य बदलाव"),  # REVIEW
    "warning_signs": ("Warning signs to look into", "जाँचने लायक चेतावनी संकेत"),  # REVIEW
    "pattern": ("Pattern across related cases", "जुड़े मामलों में एक जैसा बदलाव"),  # REVIEW
    "open_questions": ("Questions for the worker", "कामगार से पूछने के सवाल"),  # REVIEW
    "documents": ("Documents to ask for", "माँगने वाले दस्तावेज़"),  # REVIEW
}

FACT_LABELS: dict[str, Pair] = {
    "basic_pay": ("Basic pay", "मूल वेतन"),  # REVIEW
    "allowances": ("Allowances", "भत्ते"),  # REVIEW
    "total_pay": ("Total pay", "कुल वेतन"),  # REVIEW
    "daily_hours": ("Working hours", "काम के घंटे"),  # REVIEW
    "days_off": ("Days off", "छुट्टी के दिन"),  # REVIEW
    "job_title": ("Job title", "काम का पद"),  # REVIEW
    "contract_length_months": ("Contract length", "अनुबंध की अवधि"),  # REVIEW
    "probation_days": ("Probation period", "परिवीक्षा (ट्रायल) अवधि"),  # REVIEW
    "recruitment_fees_paid_by": ("Who pays recruitment fees", "भर्ती शुल्क कौन देता है"),  # REVIEW
    "passport_kept_by_employer": ("Employer keeps the passport", "नियोक्ता पासपोर्ट अपने पास रखता है"),  # REVIEW
    "deductions_permitted": ("Deductions from pay allowed", "वेतन से कटौती की अनुमति"),  # REVIEW
}

INDICATORS: dict[str, Pair] = {
    "deception": ("deception", "धोखे में रखना"),  # REVIEW
    "retention_of_identity_documents": ("keeping identity documents", "पहचान के दस्तावेज़ रख लेना"),  # REVIEW
    "withholding_of_wages": ("withholding of wages", "वेतन रोकना"),  # REVIEW
    "debt_bondage": ("debt bondage", "कर्ज़ में बाँधना"),  # REVIEW
    "excessive_overtime": ("excessive overtime", "बहुत ज़्यादा ओवरटाइम"),  # REVIEW
}

CHOICES: dict[str, Pair] = {
    "yes": ("yes", "हाँ"),  # REVIEW
    "no": ("no", "नहीं"),  # REVIEW
    "conditional": ("only in some cases", "सिर्फ़ कुछ मामलों में"),  # REVIEW
    "worker": ("the worker", "कामगार"),  # REVIEW
    "employer": ("the employer", "नियोक्ता"),  # REVIEW
    "recruiter": ("the recruiter", "भर्ती एजेंट"),  # REVIEW
    "shared": ("worker and employer together", "कामगार और नियोक्ता दोनों"),  # REVIEW
    "none": ("no one", "कोई नहीं"),  # REVIEW
    "free housing": ("free housing", "मुफ़्त आवास"),  # REVIEW
}

_PERIODS: dict[str, Pair] = {
    "day": ("per day", "प्रति दिन"),  # REVIEW
    "week": ("per week", "प्रति सप्ताह"),  # REVIEW
    "month": ("per month", "प्रति माह"),  # REVIEW
    "year": ("per year", "प्रति वर्ष"),  # REVIEW
}
_MEASURES: dict[str, tuple[Pair, Pair]] = {  # (one, many)
    "working day": (("working day", "काम का दिन"), ("working days", "काम के दिन")),  # REVIEW
    "off day": (("day off", "छुट्टी का दिन"), ("days off", "छुट्टी के दिन")),  # REVIEW
    "day off": (("day off", "छुट्टी का दिन"), ("days off", "छुट्टी के दिन")),  # REVIEW
    "day": (("day", "दिन"), ("days", "दिन")),  # REVIEW
    "hour": (("hour", "घंटा"), ("hours", "घंटे")),  # REVIEW
    "h": (("hour", "घंटा"), ("hours", "घंटे")),  # REVIEW
    "month": (("month", "महीना"), ("months", "महीने")),  # REVIEW
    "year": (("year", "साल"), ("years", "साल")),  # REVIEW
    "week": (("week", "सप्ताह"), ("weeks", "सप्ताह")),  # REVIEW
}


def number(value: int | float) -> str:
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        value = int(value)
    return str(value)


def amount(value: int | float, unit: str | None) -> Pair:
    """A number with its stored unit. The unit was already limited by the storage rules."""
    shown = number(value)
    if unit is None:
        return shown, shown
    text = " ".join(unit.split()).casefold()
    head, _, period = text.replace(" per ", "/").partition("/")
    if len(head) == 3 and head not in _MEASURES and period in _PERIODS:
        money = f"{shown} {head.upper()}"
        return f"{money} {_PERIODS[period][0]}", f"{money} {_PERIODS[period][1]}"
    if head.endswith(" days off") or head in ("days off", "day off"):
        head = "day off"
    measure = head if head in _MEASURES else head.removesuffix("s")
    if measure not in _MEASURES or (period and period not in _PERIODS):
        return f"{shown} {unit}", f"{shown} {unit}"
    one, many = _MEASURES[measure]
    words = one if value == 1 else many
    tail = (f" {_PERIODS[period][0]}", f" {_PERIODS[period][1]}") if period else ("", "")
    return f"{shown} {words[0]}{tail[0]}", f"{shown} {words[1]}{tail[1]}"


COUNTS: Pair = (
    "Terms that differ between the promise and the contract: {changes}. Warning signs to look into: "
    "{warnings}. Terms that could not be verified: {unverified}.",
    "वादे और अनुबंध के बीच अलग शर्तें: {changes}। जाँचने लायक चेतावनी संकेत: "  # REVIEW
    "{warnings}। जिन शर्तों की पुष्टि नहीं हो सकी: {unverified}।",  # REVIEW
)
CHANGED: Pair = (
    "{label}: saved as {promise} in the promise and {contract} in the contract.",
    "{label}: वादे में {promise} और अनुबंध में {contract} दर्ज है।",  # REVIEW
)
CHANGED_NO_VALUE: Pair = (
    "{label}: saved as different between the promise and the contract. Check both documents for the exact words.",
    "{label}: वादे और अनुबंध में अलग दर्ज है। सही शब्द दोनों दस्तावेज़ों में देखें।",  # REVIEW
)
OMITTED: Pair = (
    "{label}: saved as {promise} in the promise and as not stated in the contract.",
    "{label}: वादे में {promise} दर्ज है; अनुबंध में यह लिखा हुआ दर्ज नहीं है।",  # REVIEW
)
OMITTED_NO_VALUE: Pair = (
    "{label}: saved as stated in the promise and not stated in the contract.",
    "{label}: वादे में यह शर्त दर्ज है; अनुबंध में नहीं।",  # REVIEW
)
CONTRACT_ONLY: Pair = (
    "{label}: saved as not stated in the promise and {contract} in the contract.",
    "{label}: वादे में यह लिखा हुआ दर्ज नहीं है; अनुबंध में {contract} दर्ज है।",  # REVIEW
)
CONTRACT_ONLY_NO_VALUE: Pair = (
    "{label}: saved as stated in the contract and not stated in the promise.",
    "{label}: अनुबंध में यह शर्त दर्ज है; वादे में नहीं।",  # REVIEW
)
DIRECTIONS: dict[str, Pair] = {
    "worse": ("This is worse for the worker than the promise.", "यह कामगार के लिए वादे से बुरा है।"),  # REVIEW
    "better": ("This is better for the worker than the promise.", "यह कामगार के लिए वादे से बेहतर है।"),  # REVIEW
    "undetermined": ("It is not clear which is better for the worker.",
                     "कामगार के लिए कौन-सा बेहतर है, यह साफ़ नहीं है।"),  # REVIEW
}
RAISE_FIRST: Pair = ("Raise first. ", "पहले यह बात उठाएँ। ")  # REVIEW
RAISE_WARNING: Pair = (
    "Raise first: the warning sign about “{label}”.",
    "पहले यह बात उठाएँ: “{label}” से जुड़ा चेतावनी संकेत।",  # REVIEW
)
WARNING: Pair = (
    "Warning sign to look into, not proof: {indicator}, about “{label}”. Source: {title} ({url}) says: “{quote}”",
    "जाँचने लायक चेतावनी संकेत, सबूत नहीं: {indicator}, “{label}” के बारे में। स्रोत: {title} ({url}) में लिखा है: “{quote}”",  # REVIEW
)
WARNING_NO_SOURCE: Pair = (
    "Warning sign to look into, not proof: {indicator}, about “{label}”. No source is stored for this sign.",
    "जाँचने लायक चेतावनी संकेत, सबूत नहीं: {indicator}, “{label}” के बारे में। इस संकेत का कोई स्रोत दर्ज नहीं है।",  # REVIEW
)
WARNING_NO_INDICATOR: Pair = (
    "Warning sign to look into, not proof, about “{label}”. No source is stored for this sign.",
    "“{label}” के बारे में जाँचने लायक चेतावनी संकेत, सबूत नहीं। इस संकेत का कोई स्रोत दर्ज नहीं है।",  # REVIEW
)
MATCHED_ON: dict[str, Pair] = {
    "name": ("recruiter name", "भर्ती एजेंट का नाम"),  # REVIEW
    "licence": ("recruiter licence number", "भर्ती एजेंट का लाइसेंस नंबर"),  # REVIEW
}
AND: Pair = (" and ", " और ")  # REVIEW
PATTERN: Pair = (
    "These cases have the same change in “{label}”. The recruiter is a possible match only; check before relying on it.",
    "इन मामलों में “{label}” में एक जैसा बदलाव है। भर्ती एजेंट का मेल सिर्फ़ संभावित है; भरोसा करने से पहले जाँचें।",  # REVIEW
)
PATTERN_THIS: Pair = (" This case, saved {date}: {body}", " यह मामला, {date} को सहेजा गया: {body}")  # REVIEW
PATTERN_OTHER: Pair = (
    " Case {case_id}, saved {date}, matched on {matched}: {body}",
    " मामला {case_id}, {date} को सहेजा गया, मेल का आधार {matched}: {body}",  # REVIEW
)

QUESTIONS: dict[str, Pair] = {
    "clearer_copy": (
        "“{label}” could not be verified. Can you send a clearer photo or copy of both documents?",
        "“{label}” की पुष्टि नहीं हो सकी। क्या आप दोनों दस्तावेज़ों की साफ़ फ़ोटो या कॉपी भेज सकते हैं?",  # REVIEW
    ),
    "what_promised": (
        "What were you told about “{label}”, and by whom?",
        "“{label}” के बारे में आपको क्या बताया गया था, और किसने बताया था?",  # REVIEW
    ),
    "told_before": (
        "Did anyone tell you about the difference in “{label}” before you got the contract?",
        "क्या अनुबंध मिलने से पहले किसी ने आपको “{label}” के अंतर के बारे में बताया था?",  # REVIEW
    ),
    "signed": (
        "Have you already signed the contract that has this difference in “{label}”?",
        "क्या आप उस अनुबंध पर दस्तख़त कर चुके हैं जिसमें “{label}” का यह अंतर है?",  # REVIEW
    ),
    "paid": (
        "About “{label}”: have you paid any money already? If so, how much, to whom, and is there a receipt?",
        "“{label}” के बारे में: क्या आप कोई पैसा दे चुके हैं? अगर हाँ, तो कितना, किसे, और क्या रसीद है?",  # REVIEW
    ),
    "passport_where": (
        "About “{label}”: where is your passport now, and who has it?",
        "“{label}” के बारे में: आपका पासपोर्ट अभी कहाँ है और किसके पास है?",  # REVIEW
    ),
}

DOCUMENTS: dict[str, Pair] = {
    "promise_original": (
        "Ask for the original job promise (message, poster or typed text), unedited.",
        "नौकरी का मूल वादा (संदेश, पोस्टर या लिखा हुआ पाठ) बिना बदलाव के माँगें।",  # REVIEW
    ),
    "contract_clear_copy": (
        "Ask for a clear copy of the contract with every page.",
        "अनुबंध के सभी पन्नों की साफ़ कॉपी माँगें।",  # REVIEW
    ),
    "payment_receipts": (
        "Ask for receipts or records of any money paid to the recruiter or employer.",
        "भर्ती एजेंट या नियोक्ता को दिए गए किसी भी पैसे की रसीद या रिकॉर्ड माँगें।",  # REVIEW
    ),
    "job_papers": (
        "Ask for any offer letter, visa or work permit paper that names the job title.",
        "कोई भी ऑफ़र लेटर, वीज़ा या वर्क परमिट का कागज़ माँगें जिसमें काम का पद लिखा हो।",  # REVIEW
    ),
    "recruiter_papers": (
        "Ask for the recruiting agent's registration number and any written agreement with the agent.",
        "भर्ती एजेंट का रजिस्ट्रेशन नंबर और एजेंट के साथ हुआ कोई लिखित समझौता माँगें।",  # REVIEW
    ),
}
ABOUT: Pair = (" (About “{label}”.)", " (“{label}” के बारे में।)")  # REVIEW
