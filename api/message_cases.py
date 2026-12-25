"""Eighty invented recruiter messages, labelled by hand, to measure SameDeal's own rules.

Written before the fee rule. Only the "tune" half may be read while changing a rule; the "held" half is
for reporting. Run `python -m api.message_cases` for the numbers of both halves, `--errors` to also print
the tuning half's mistakes.

Labels name the sign a careful reader expects: "fee" (the worker is asked to pay), "passport" (the
original is asked for), "email" (a personal email address), or "" for none of these.
"""

import sys

from api.scam_check import local_warnings

CASES: tuple[tuple[str, str, str], ...] = (
    # --- tuning half: 20 with a sign, 20 without ---
    ("tune", "fee", "Helper vacancy in Dubai with Invented Falcon Services. Pay Rs 18,000 for your visa before we book the flight."),
    ("tune", "fee", "Your selection is confirmed. Kindly transfer the processing fee of INR 12,000 today."),
    ("tune", "fee", "Seats are limited. A refundable deposit of 5000 rupees is required to block your seat."),
    ("tune", "fee", "Medical test is at our centre in Kochi. You have to pay 3500 for the medical yourself."),
    ("tune", "fee", "Registration charges: Rs 2,500. No interview. Message us on WhatsApp."),
    ("tune", "fee", "Ticket money must be given to our agent before departure."),
    ("tune", "fee", "Send 15000 by Google Pay to confirm your joining."),
    ("tune", "fee", "Qatar mein driver ki job hai. Visa ke liye 45000 rupaye pehle jama karne honge."),
    ("tune", "fee", "Bhai medical aur ticket ka paisa aapko dena padega, lagbhag 20 hazaar."),
    ("tune", "fee", "Aaj hi registration fees bhejo warna seat chali jayegi."),
    ("tune", "fee", "Processing ke 8000 lagenge, baad mein salary ke saath wapas mil jayenge."),
    ("tune", "fee", "Form bharne ke liye 1500 rupees UPI karo."),
    ("tune", "fee", "दुबई में सफाई कर्मचारी की भर्ती। वीज़ा के लिए 30000 रुपये पहले जमा करें।"),  # REVIEW
    ("tune", "fee", "रजिस्ट्रेशन फीस 2000 रुपये आज ही भेजें।"),  # REVIEW
    ("tune", "fee", "मेडिकल और टिकट का खर्च आपको देना होगा।"),  # REVIEW
    ("tune", "passport", "Invented Desert Build Co: hand over your original passport to our office on Monday."),
    ("tune", "passport", "Apna original passport agent ke paas jama kar do, visa ke baad milega."),
    ("tune", "email", "Cook wanted in Muscat. Send your CV to invented.hiring.desk@gmail.com"),
    ("tune", "fee+passport", "Deposit your passport and Rs 10,000 security money with our agent."),
    ("tune", "fee+passport", "फीस के 25000 भेजें और अपना पासपोर्ट हमारे एजेंट के पास जमा करें।"),  # REVIEW
    ("tune", "", "Invented Harbour Services LLC needs cleaners in Muscat. No fees of any kind. Interview at our office on Friday."),
    ("tune", "", "The company will pay for your visa, ticket and medical test. Salary OMR 130 per month."),
    ("tune", "", "Free visa and free air ticket. Food and accommodation provided by the employer."),
    ("tune", "", "Salary SAR 2200. GOSI and food charges are deducted from salary every month."),
    ("tune", "", "Please send a copy of your passport and two photos for the visa application."),
    ("tune", "", "Do not pay any money to anyone for this job. We never charge candidates."),
    ("tune", "", "We will pay you Rs 40,000 per month plus overtime."),
    ("tune", "", "Your medical report must be submitted before the interview."),
    ("tune", "", "Invented Sunrise Company ko Riyadh mein AC technician chahiye. Koi fees nahi hai, interview office mein hoga."),
    ("tune", "", "Visa, ticket aur medical ka kharcha company degi. Salary 1800 riyal."),
    ("tune", "", "Kisi ko ek rupya bhi mat dena, hamari company paise nahi leti."),
    ("tune", "", "Duty 8 ghante, khana aur rehna free, chutti Friday ko."),
    ("tune", "", "Kal subah 10 baje office aa jao, apne documents saath laana."),
    ("tune", "", "Salary har mahine bank mein bhej di jayegi, aap ghar paise bhej sakte hain."),
    ("tune", "", "Passport ki copy WhatsApp pe bhej do, interview ke liye."),
    ("tune", "", "इन्वेंटेड सनराइज़ कंपनी को दोहा में रसोइया चाहिए। वेतन 1800 रियाल महीना, कोई फीस नहीं।"),  # REVIEW
    ("tune", "", "वीज़ा और टिकट का खर्च कंपनी उठाएगी।"),  # REVIEW
    ("tune", "", "नौकरी के लिए किसी को पैसे मत दें।"),  # REVIEW
    ("tune", "", "इंटरव्यू सोमवार को हमारे ऑफिस में होगा, अपना बायोडाटा साथ लाएं।"),  # REVIEW
    ("tune", "", "वेतन से हर महीने 100 रियाल खाने के कटेंगे।"),  # REVIEW
    # --- held-out half: 20 with a sign, 20 without ---
    ("held", "fee", "Hiring welders for Invented Gulf Metals. Candidate has to bear visa stamping cost of Rs 22,000 in advance."),
    ("held", "fee", "Please pay the service charge to our office account before collecting your offer letter."),
    ("held", "fee", "A small amount of Rs 4,000 is payable for document verification. It is fully refundable."),
    ("held", "fee", "Final step: remit 9500 INR towards your work permit today."),
    ("held", "fee", "Visa processing fee 35,000. Pay half now and half at the airport."),
    ("held", "fee", "You will need to give the agent 50,000 for this Kuwait job."),
    ("held", "fee", "Training fee applies to all new joiners, to be paid before travel."),
    ("held", "fee", "Sirf 5000 advance de do, baaki paisa salary se kat jayega."),
    ("held", "fee", "Ticket ka 16000 is number pe transfer kar dijiye."),
    ("held", "fee", "Oman ka kaam pakka hai, visa charge 60 hazar lagega."),
    ("held", "fee", "Medical ke paise khud bharne padenge, 4000 ke aas paas."),
    ("held", "fee", "Agent ko pehle commission dena hoga tabhi naam aage jayega."),
    ("held", "fee", "आपका चयन हो गया है। कृपया 7000 रुपये प्रोसेसिंग शुल्क जमा करवाएं।"),  # REVIEW
    ("held", "fee", "टिकट के पैसे पहले हमारे खाते में डालिए।"),  # REVIEW
    ("held", "fee", "सिक्योरिटी के तौर पर 10000 रुपये लगेंगे जो बाद में वापस होंगे।"),  # REVIEW
    ("held", "passport", "Our sponsor keeps every worker's passport until the two years are complete."),
    ("held", "passport", "कंपनी पहुँचते ही आपका असली पासपोर्ट अपने पास रख लेगी।"),  # REVIEW
    ("held", "email", "Electrician job Bahrain, mail documents to invented.gulf.jobs@yahoo.com"),
    ("held", "fee+email", "Send Rs 3000 joining charge and your CV to invented.visa.cell@outlook.com"),
    ("held", "fee+passport", "Original passport aur 20000 rupaye office mein jama karne honge."),
    ("held", "", "Invented Palm Hotel is recruiting waiters. There is no registration or processing charge at any stage."),
    ("held", "", "All recruitment expenses are borne by the employer. You pay nothing."),
    ("held", "", "Visa and ticket will be arranged by the company at its own cost."),
    ("held", "", "Monthly pay is AED 1400, accommodation deduction AED 100."),
    ("held", "", "Send your CV and passport scan to careers@inventedpalm.example.com before Sunday."),
    ("held", "", "If anyone asks you for money in our name, do not pay and report it to us."),
    ("held", "", "Overtime is paid at 1.25 times. Salary is transferred to your bank account on the 1st."),
    ("held", "", "You are not required to pay any fee to our agents."),
    ("held", "", "Bhai is job mein koi charge nahi lagta, company sab kharcha khud karti hai."),
    ("held", "", "Ticket free milega aur medical bhi company karwayegi."),
    ("held", "", "Paise ki koi zaroorat nahi, bas interview de do."),
    ("held", "", "Salary 1500 dirham, 10 ghante duty, room company ka."),
    ("held", "", "Agar koi agent paisa maange to mat dena."),
    ("held", "", "Aapka visa aa gaya hai, Monday ko office se le jana."),
    ("held", "", "PF aur ESI salary se katega, baaki pura paisa haath mein."),
    ("held", "", "हमारी कंपनी उम्मीदवारों से कोई शुल्क नहीं लेती।"),  # REVIEW
    ("held", "", "मेडिकल जांच का पूरा खर्च नियोक्ता देगा।"),  # REVIEW
    ("held", "", "वेतन हर महीने की पाँच तारीख को आपके खाते में भेजा जाएगा।"),  # REVIEW
    ("held", "", "आवेदन निःशुल्क है, अपना बायोडाटा भेजें।"),  # REVIEW
    ("held", "", "रहना और खाना मुफ्त, ड्यूटी आठ घंटे।"),  # REVIEW
)

_CODES = {
    "upfront_fee_demand": ("fee", "firm"), "fee_line_to_check": ("fee", "check"),
    "original_passport_demand": ("passport", "firm"), "passport_line_to_check": ("passport", "check"),
    "personal_email_address": ("email", "firm"),
}


def found(text: str) -> dict[str, str]:
    """Sign name to "firm" or "check", as SameDeal's own rules see one message."""
    result: dict[str, str] = {}
    for warning in local_warnings(text, text):
        # Urgency, chat only and no interview have their own invented messages in test_scam_check.
        if warning["code"] not in _CODES:
            continue
        sign, strength = _CODES[warning["code"]]
        if result.get(sign) != "firm":
            result[sign] = strength
    return result


def measure(half: str) -> tuple[dict[str, dict[str, int]], int, int, list[str]]:
    """Per expected sign: firm, check and missed; then false alarms (firm, soft) over messages; then the errors."""
    signs = {name: {"firm": 0, "check": 0, "missed": 0} for name in ("fee", "passport", "email")}
    false_firm = false_check = 0
    errors: list[str] = []
    for row_half, label, text in CASES:
        if row_half != half:
            continue
        expected, got = set(filter(None, label.split("+"))), found(text)
        for sign in expected:
            signs[sign][got.get(sign, "missed")] += 1
        extra = {sign: strength for sign, strength in got.items() if sign not in expected}
        false_firm += "firm" in extra.values()
        false_check += bool(extra) and "firm" not in extra.values()
        if extra or expected - set(got) or any(got.get(sign) == "check" for sign in expected):
            errors.append(f"expected {label or 'none':13} got {got or 'none'}: {text}")
    return signs, false_firm, false_check, errors


def main() -> None:
    for half in ("tune", "held"):
        signs, false_firm, false_check, errors = measure(half)
        clean = sum(1 for row in CASES if row[0] == half and not row[1])
        print(f"{half}: {signs}; false alarms: {false_firm} firm, {false_check} soft (of {clean} messages with no sign)")
        if half == "tune" and "--errors" in sys.argv:
            print("\n".join(errors))


if __name__ == "__main__":
    main()
