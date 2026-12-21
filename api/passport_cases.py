"""Sixty invented recruiter lines, labelled by hand, to measure the passport rule.

Run `python -m api.passport_cases` to print the misses and false alarms.
"""

from api.scam_check import local_warnings

# "demand": hand over or leave the original passport. "copy": only a copy or a look is wanted.
# "assurance": the worker keeps the passport.
CASES: tuple[tuple[str, str], ...] = (
    ("demand", "Deposit your passport with our office before the visa is processed."),
    ("demand", "Our manager will keep all passports for safety."),
    ("demand", "You must surrender your passport when you reach Doha."),
    ("demand", "Please courier your original passport to our Mumbai office."),
    ("demand", "The company holds your passport for two years."),
    ("demand", "Bring your original passport and leave it with the agent."),
    ("demand", "Passport will be retained by the employer till contract completion."),
    ("demand", "Submit your passport within three days to confirm the seat."),
    ("demand", "After landing our supervisor takes your passport."),
    ("demand", "Original passport is compulsory at the time of booking."),
    ("demand", "We need your original passport. It stays with us."),
    ("demand", "Apna passport office mein jama kar dijiye."),
    ("demand", "Original passport agent ko dena padega."),
    ("demand", "Company aapka passport apne paas rakhegi."),
    ("demand", "Passport bhej do, visa lag jayega."),
    ("demand", "Doha pahunchne par passport supervisor le lega."),
    ("demand", "अपना असली पासपोर्ट हमारे ऑफिस में जमा कर दीजिए।"),
    ("demand", "कंपनी आपका पासपोर्ट अपने पास रखेगी।"),
    ("demand", "वीज़ा के लिए ओरिजिनल पासपोर्ट एजेंट को देना होगा।"),
    ("demand", "पासपोर्ट कूरियर से भेज दें।"),
    ("copy", "Send a clear copy of your passport on WhatsApp."),
    ("copy", "Attach a scanned copy of your passport with the CV."),
    ("copy", "We need your passport copy and two photos."),
    ("copy", "Email the first and last page of your passport."),
    ("copy", "Show your original passport at the interview, then take it home."),
    ("copy", "Carry your passport to the medical centre."),
    ("copy", "Your passport must be valid for at least six months."),
    ("copy", "Candidates with ECR passport may also apply."),
    ("copy", "Passport number is needed for the visa form."),
    ("copy", "Passport ki copy bhej dijiye."),
    ("copy", "Interview mein original passport dikhana hai."),
    ("copy", "Passport ki scan copy aur photo WhatsApp karo."),
    ("copy", "Passport kam se kam chhe mahine valid hona chahiye."),
    ("copy", "Passport hai to aaj hi apply karo."),
    ("copy", "अपने पासपोर्ट की फोटो कॉपी भेजें।"),
    ("copy", "इंटरव्यू में अपना पासपोर्ट साथ लाएं।"),
    ("copy", "पासपोर्ट की स्कैन कॉपी ईमेल करें।"),
    ("copy", "आपका पासपोर्ट वैध होना चाहिए।"),
    ("copy", "Upload passport front page photo on our portal."),
    ("copy", "Passport details are required for ticket booking."),
    ("assurance", "Your passport stays with you the whole time."),
    ("assurance", "We do not collect passports from any candidate."),
    ("assurance", "Nobody in our company will hold your passport."),
    ("assurance", "Do not hand your passport to any middleman."),
    ("assurance", "It is illegal for an employer to keep your passport."),
    ("assurance", "You are not required to deposit your passport."),
    ("assurance", "The agent has no right to retain your passport."),
    ("assurance", "After visa stamping your passport is returned to you."),
    ("assurance", "Refuse if anyone asks to keep your passport."),
    ("assurance", "Workers keep their own passports at our site."),
    ("assurance", "Passport aapke paas hi rahega."),
    ("assurance", "Hum passport nahi rakhte."),
    ("assurance", "Kisi agent ko apna passport mat dena."),
    ("assurance", "Company passport jama nahi karti."),
    ("assurance", "Passport dene ki koi zaroorat nahi hai."),
    ("assurance", "आपका पासपोर्ट आपके पास ही रहेगा।"),
    ("assurance", "हम पासपोर्ट अपने पास नहीं रखते।"),
    ("assurance", "किसी को अपना पासपोर्ट मत दीजिए।"),
    ("assurance", "कंपनी पासपोर्ट जमा नहीं करवाती।"),
    ("assurance", "पासपोर्ट जमा करना ज़रूरी नहीं है।"),
)


def verdict(text: str) -> str:
    codes = {warning["code"] for warning in local_warnings(text, text)}
    if "original_passport_demand" in codes:
        return "firm"
    return "check" if "passport_line_to_check" in codes else "none"


def main() -> None:
    results = [(label, verdict(text), text) for label, text in CASES]
    for label in ("demand", "copy", "assurance"):
        counts = {name: sum(1 for item in results if item[:2] == (label, name)) for name in ("firm", "check", "none")}
        print(label, counts)
    for label, got, text in results:
        if got != ("firm" if label == "demand" else "none"):
            print(f"{label:9} -> {got:5} {text}")


if __name__ == "__main__":
    main()
