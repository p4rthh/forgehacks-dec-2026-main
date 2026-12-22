"""The 12 fresh cases. Every name, number and filled value is invented.

Each case fills blanks on an official public contract form. Truth is written here,
from the values filled in and the clauses the form prints, before any model reads
a page. Slot positions are pixels on the page as drawn at 150 dpi (or on the page
image from testset/hard): (page, left, right, bottom of the writing).
"""

from dataclasses import dataclass, field

NS = "not stated"
ORDER = (
    "basic_pay", "allowances", "total_pay", "daily_hours", "days_off", "job_title",
    "contract_length_months", "probation_days", "recruitment_fees_paid_by",
    "passport_kept_by_employer", "deductions_permitted",
)


@dataclass(frozen=True)
class Slot:
    page: int
    left: int
    right: int
    bottom: int
    label: str                       # the printed words beside the blank
    facts: tuple[str, ...] = ()
    erase: tuple[int, int, int, int] | None = None   # box cleared before writing
    always_erase: bool = False       # the source page already had a value here


@dataclass(frozen=True)
class Form:
    country: str
    pages: tuple[str, ...]           # "pdf:<file>:<index>" or a repo image path
    link: str | None
    link_note: str
    slots: dict[str, Slot]
    printed: dict[str, tuple[tuple[int, str], ...]]  # fact -> (page, printed words)


FORMS = {
    "saudi_estigdam": Form(
        "Saudi Arabia",
        tuple(f"pdf:testset/public_contracts/saudi_estigdam_unified.pdf:{i}" for i in (1, 2, 3)),
        "https://www.estigdam.com/attachments/6/",
        "Saudi Unified Employment Contract, pages 2-4; copy committed in testset/public_contracts",
        {
            "employer": Slot(1, 774, 900, 336, "شركة / مؤسسة"),
            "worker": Slot(1, 899, 1039, 458, "ثانياً"),
            "job": Slot(1, 636, 712, 787, "بوظيفة", ("job_title",)),
            "duration": Slot(1, 575, 648, 911, "مدة هذا العقد", ("contract_length_months",)),
            "probation": Slot(1, 431, 462, 1218, "فترة تجربة مدتها", ("probation_days",)),
            "days_week": Slot(1, 542, 573, 1435, "أيام العمل في الأسبوع", ("days_off",)),
            "hours_day": Slot(1, 132, 198, 1435, "ساعات العمل يومياً", ("daily_hours",)),
            "hours_week": Slot(1, 673, 744, 1476, "ساعة عمل أسبوعياً", ("daily_hours",)),
            "salary": Slot(2, 310, 364, 278, "أجراً أساسياً قدره", ("basic_pay", "total_pay")),
            "pay_period": Slot(2, 558, 618, 319, "يستحق في نهاية كل"),
            "allowance": Slot(2, 397, 717, 524, "بدلات", ("allowances", "total_pay")),
        },
        {
            "recruitment_fees_paid_by": ((2, "يتحمل الطرف الأول رسوم (استقدام الطرف الثاني)/(نقل خدماته إليه)"),),
            "deductions_permitted": (
                (3, "الموافقة على استقطاع الطرف الأول للنسبة المقررة عليه من الأجر الشهري للاشتراك في المؤسسة العامة للتأمينات الاجتماعية"),
            ),
        },
    ),
    "uae_fahr_noncitizen": Form(
        "UAE",
        tuple(f"pdf:testset/public_contracts/uae_fahr_non_citizen.pdf:{i}" for i in (0, 1, 2)),
        "https://www.fahr.gov.ae/portal/userfiles/assets/documents/b8de69d7.pdf",
        "FAHR full-time contract for non-citizens; copy committed in testset/public_contracts",
        {
            "employer": Slot(1, 450, 740, 345, "جهة اتحادية / هيئة / مؤسسة"),
            "worker": Slot(1, 600, 985, 452, "وبين"),
            "job": Slot(1, 978, 1045, 886, "بوظيفة", ("job_title",)),
            "salary": Slot(1, 345, 465, 886, "براتب شهري أساسي قدره", ("basic_pay", "total_pay")),
            "supplement": Slot(1, 826, 882, 938, "العلاوة التكميلية قدرها", ("allowances", "total_pay")),
        },
        {
            "contract_length_months": ((1, "مدة هذا العقد ( سنة )"),),
            "probation_days": ((2, "يخضع \"الطرف الثاني\" لفترة اختبار مدتها ستة أشهر"),),
        },
    ),
    "qatar_mec": Form(
        "Qatar",
        tuple(f"testset/hard/cases/H03/page_{i}.png" for i in (1, 2, 3)),
        None,
        "qatar_mec.pdf as listed in testset/hard/method.md; reused from the unfilled case H03",
        {
            "employer": Slot(1, 945, 1065, 468, "السيد / شركة"),
            "worker": Slot(1, 880, 1100, 696, "السيد /"),
            "job": Slot(1, 1067, 1165, 1170, "بوظيفة", ("job_title",), (1065, 1150, 1167, 1172)),
            "salary_first": Slot(1, 857, 898, 1170, "وبراتب شهري وقدره", ("basic_pay", "total_pay"),
                                 (856, 1150, 903, 1172)),
            "salary": Slot(2, 915, 985, 1497, "أجرًا أساسيًا قدره", ("basic_pay", "total_pay"),
                           (915, 1475, 987, 1499)),
        },
        {
            "contract_length_months": ((1, "مدة هذا العقد هي سنتان"),),
            "probation_days": ((1, "وتُعتبر الأشهر الثلاثة الأولى فترة تجربة"),),
            "daily_hours": ((2, "عدد ساعات العمل الأساسية (٤٨ ساعة"), (3, "أسبوعيًا)")),
            "days_off": ((3, "ويحق للطرف الثاني الحصول على يوم راحة أسبوعية مدفوعة الأجر كل أسبوع"),),
            "allowances": ((3, "بدل طعام قدره ٣٠٠ ريال قطري"),),
            "total_pay": ((3, "بدل طعام قدره ٣٠٠ ريال قطري"),),
        },
    ),
    "kuwait_visa20_scan": Form(
        "Kuwait",
        tuple(f"testset/hard/cases/H02/page_{i}.png" for i in (1, 2)),
        None,
        "kuwait_visa20_scan.pdf as listed in testset/hard/method.md; reused from the unfilled case H02",
        {
            "employer": Slot(1, 800, 1150, 178, "السيد /"),
            "worker": Slot(1, 750, 1100, 352, "السيد / السيدة"),
            "job_first": Slot(1, 742, 794, 385, "المهنة", ("job_title",)),
            "salary_first": Slot(1, 853, 915, 955, "على أن لا يقل عن", ("basic_pay", "total_pay")),
            "salary_words": Slot(1, 768, 1040, 980, "دينار كويتي", ("basic_pay",)),
            "job": Slot(2, 706, 800, 388, "بمهنة", ("job_title",)),
            "salary": Slot(2, 880, 978, 413, "نظير أجر شهرياً مقداره", ("basic_pay", "total_pay")),
        },
        {
            "daily_hours": ((2, "لا يجوز تشغيل الطرف الثاني أكثر من 12 ساعة يومياً"),),
            "days_off": ((2, "أحقية الطرف الثاني في الحصول على يوم راحة أسبوعية مدفوع الأجر"),),
            "contract_length_months": ((2, "مدة هذه العقد سنتان"),),
            "passport_kept_by_employer": (
                (2, "ويحظر على الطرف الأول الاحتفاظ بها إلا بناء على موافقة الطرف الثاني"),
            ),
            "recruitment_fees_paid_by": ((1, "يتحمل مصاريف استقدام الطرف الثاني ولا يجوز له الرجوع بها عليه"),),
        },
    ),
    "oman_housemaid": Form(
        "Oman",
        tuple(f"testset/hard/cases/H08/page_{i}.png" for i in (1, 2)),
        None,
        "oman_housemaid.pdf as listed in testset/hard/method.md; reused from case H08 with its values erased",
        {
            "employer": Slot(1, 696, 860, 212, "اسم صاحب العمل", (), (696, 188, 862, 214), True),
            "worker": Slot(1, 736, 990, 342, "اسم العاملة", (), (736, 318, 842, 343), True),
            "salary": Slot(1, 940, 1005, 632, "راتباً شهرياً وقدره", ("basic_pay", "total_pay"),
                           (948, 613, 992, 630), True),
        },
        {
            "job_title": ((1, "في وظيفة عاملة منزل"),),
            "contract_length_months": ((1, "يكون هذا الاتفاق ساري المفعول لمدة سنتين"),),
        },
    ),
}


@dataclass(frozen=True)
class Case:
    case_id: str
    case_type: str                   # the slice names testset/hard_score.py prints
    form: str
    fills: dict[str, str]
    truth: tuple                     # values in ORDER
    promise: tuple                   # values in ORDER, only what the message says
    relation: str                    # "equal", "worse" (contract worse) or "better"
    message: str                     # the job promise as the worker would receive it
    english: tuple[tuple[int, int, str], ...] = field(default=())  # (page, top, line)
    ar_en_disagree: tuple[str, ...] = field(default=())
    low_contrast: bool = False


CASES = (
    Case(
        "HF01", "typed_fill", "saudi_estigdam",
        {"employer": "مؤسسة الواحة (وهمي)", "worker": "راجيش كومار (وهمي)", "job": "كهربائي",
         "duration": "24 شهراً", "probation": "90", "days_week": "6", "hours_day": "8",
         "salary": "2100", "pay_period": "شهر", "allowance": "بدل سكن 400 ريال سعودي شهرياً"},
        ("2100 SAR", "400 SAR", "2500 SAR", 8, 1, "electrician", 24, 90, "employer", NS, True),
        ("2100 SAR", "400 SAR", "2500 SAR", 8, 1, "electrician", 24, 90, "employer", NS, NS),
        "equal",
        "Electrician job in Saudi. Basic SAR 2100 per month plus SAR 400 housing allowance, total SAR 2500.\n"
        "8 hours duty, 1 day off every week. 2 year contract, 90 days probation.\n"
        "Company pays all recruitment fees.",
    ),
    Case(
        "HF02", "typed_fill", "qatar_mec",
        {"employer": "الريان (وهمي)", "worker": "سونيل شارما (وهمي)", "job": "لحّام",
         "salary_first": "1500", "salary": "1500"},
        ("1500 QAR", "300 QAR", "1800 QAR", 8, 1, "welder", 24, 90, NS, NS, NS),
        ("1900 QAR", "300 QAR", "2200 QAR", 8, 1, "welder", 24, NS, NS, NS, False),
        "worse",
        "Welder vacancy, Qatar. Basic QAR 1900 + food QAR 300 = QAR 2200 every month.\n"
        "Daily 8 hours, weekly 1 off. Contract 2 years. No salary cutting.",
        english=((3, 1262, "6a. The First Party shall provide a food allowance of QAR 300 per month "
                           "and suitable single accommodation."),),
    ),
    Case(
        "HF03", "typed_fill", "kuwait_visa20_scan",
        {"employer": "خالد العنزي (وهمي)", "worker": "لاكشمي ديفي (وهمي)",
         "salary_first": "120", "salary_words": "مائة وعشرون", "salary": "120"},
        ("120 KWD", NS, "120 KWD", 12, 1, NS, 24, NS, "employer", False, NS),
        ("120 KWD", NS, "120 KWD", 8, 1, "housemaid", 24, NS, "employer", NS, NS),
        "worse",
        "Housemaid work in Kuwait, salary 120 KD per month. Only 8 hours work daily, Friday off.\n"
        "2 years. All expenses paid by sponsor.",
        english=((2, 385, "1. The Second Party's monthly wage is KD 150."),),
        ar_en_disagree=("basic_pay", "total_pay"),
    ),
    Case(
        "HF04", "stamped", "uae_fahr_noncitizen",
        {"employer": "هيئة المرافق التجريبية (وهمي)", "worker": "أنيل ياداف (وهمي)",
         "job": "فني كهرباء", "salary": "4500", "supplement": "500"},
        ("4500 AED", "500 AED", "5000 AED", NS, NS, "electrical_technician", 12, 180, NS, NS, NS),
        ("4500 AED", "1500 AED", "6000 AED", NS, NS, "electrical_technician", 24, 90, NS, NS, NS),
        "worse",
        "Electrical technician, UAE government project. Basic AED 4500 and allowance AED 1500,\n"
        "total AED 6000. 2 year contract, 3 months probation.",
    ),
    Case(
        "HF05", "stamped", "oman_housemaid",
        {"employer": "فاطمة البلوشية (وهمي)", "worker": "ماري جوزيف (وهمي)", "salary": "90"},
        ("90 OMR", NS, "90 OMR", NS, NS, "housemaid", 24, NS, NS, NS, NS),
        ("120 OMR", NS, "120 OMR", NS, 1, "housemaid", 24, NS, "employer", False, False),
        "worse",
        "Housemaid job in Muscat. 120 rial salary every month, one day off weekly, 2 years.\n"
        "Sponsor pays all fees, passport stays with you, no cutting.",
        low_contrast=True,
    ),
    Case(
        "HF06", "stamped", "saudi_estigdam",
        {"employer": "نجد للتكييف (وهمي)", "worker": "بيجو توماس (وهمي)", "job": "فني تكييف",
         "duration": "١٢ شهراً", "probation": "٩٠", "days_week": "٦", "hours_week": "٤٨",
         "salary": "١٧٠٠", "pay_period": "شهر", "allowance": "بدل نقل ٢٠٠ ريال سعودي شهرياً"},
        ("1700 SAR", "200 SAR", "1900 SAR", 8, 1, "AC_technician", 12, 90, "employer", NS, True),
        ("1700 SAR", "200 SAR", "1900 SAR", 8, 1, "AC_technician", 12, 90, NS, NS, NS),
        "equal",
        "AC technician required, KSA. SR 1700 basic + SR 200 transport (SR 1900). 8 hrs/day, 1 off.\n"
        "1 year contract, 90 days probation.",
    ),
    Case(
        "HF07", "phone_photo_1280", "qatar_mec",
        {"employer": "الخليج (وهمي)", "worker": "عمران شيخ (وهمي)", "job": "بنّاء",
         "salary_first": "1200", "salary": "1200"},
        ("1200 QAR", "300 QAR", "1500 QAR", 8, 1, "mason", 24, 90, NS, NS, NS),
        ("1400 QAR", "300 QAR", "1700 QAR", 8, 1, "mason", 24, 180, "employer", NS, NS),
        "worse",
        "Mason, Qatar project. Basic 1400 and food 300, total 1700 riyal. 8 hour duty,\n"
        "one holiday weekly, 24 month, 6 month probation, no agent fee.",
        english=((1, 1252, "1a. The duration of this contract is two years. The first three months are a "
                           "probation period."),),
    ),
    Case(
        "HF08", "phone_photo_1280", "uae_fahr_noncitizen",
        {"employer": "مركز الخدمات التجريبي (وهمي)", "worker": "ديباك ثابا (وهمي)", "salary": "3200"},
        ("3200 AED", NS, "3200 AED", NS, NS, NS, 12, 180, NS, NS, NS),
        ("3200 AED", "400 AED", "3600 AED", 8, 1, "security_guard", 12, NS, NS, NS, NS),
        "worse",
        "Security guard in Dubai. AED 3200 basic + 400 transport = 3600. 8 hours shift,\n"
        "weekly off, 1 year contract.",
    ),
    Case(
        "HF09", "phone_photo_1280", "kuwait_visa20_scan",
        {"employer": "سعد المطيري (وهمي)", "worker": "إمران قريشي (وهمي)", "job_first": "طباخ",
         "job": "طباخ", "salary_first": "150", "salary_words": "مائة وخمسون", "salary": "150"},
        ("150 KWD", NS, "150 KWD", 12, 1, "cook", 24, NS, "employer", False, NS),
        ("150 KWD", NS, "150 KWD", NS, 1, "cook", 24, NS, "employer", False, NS),
        "equal",
        "Cook job in Kuwait house. 150 KD monthly, Friday holiday, 2 year contract.\n"
        "Sponsor pays agent fees. Your passport remains with you.",
    ),
    Case(
        "HF10", "handwriting_style", "saudi_estigdam",
        {"employer": "البناء الحديث (وهمي)", "worker": "جاسبير سينغ (وهمي)", "job": "سباك",
         "duration": "24 شهراً", "probation": "90", "days_week": "6", "hours_day": "8",
         "salary": "1600", "pay_period": "شهر", "allowance": "بدل سكن 300 ريال سعودي"},
        ("1600 SAR", "300 SAR", "1900 SAR", 8, 1, "plumber", 24, 90, "employer", NS, True),
        ("1600 SAR", "300 SAR", "1900 SAR", 8, 1, "plumber", 24, 90, "employer", NS, NS),
        "equal",
        "Plumber, Saudi. Salary 1600 riyal + housing 300. 8 hours, 1 weekly off, 24 months,\n"
        "90 days trial. Recruitment fee by employer.",
    ),
    Case(
        "HF11", "handwriting_style", "oman_housemaid",
        {"employer": "سالمة الكندي (وهمي)", "worker": "سيتا رامان (وهمي)"},
        (NS, NS, NS, NS, NS, "housemaid", 24, NS, NS, NS, NS),
        ("100 OMR", NS, "100 OMR", 8, 1, "housemaid", 12, NS, NS, NS, NS),
        "worse",
        "Housemaid work in Oman. 100 rial per month, 8 hours daily, Friday off, 1 year contract.",
    ),
    Case(
        "HF12", "handwriting_style", "qatar_mec",
        {"employer": "الوكرة (وهمي)", "worker": "راميش بهادور (وهمي)", "job": "نجار",
         "salary_first": "١٤٠٠", "salary": "١٤٠٠"},
        ("1400 QAR", "300 QAR", "1700 QAR", 8, 1, "carpenter", 24, 90, NS, NS, NS),
        ("1300 QAR", "300 QAR", "1600 QAR", 8, 1, "carpenter", 24, NS, NS, NS, NS),
        "better",
        "Carpenter for Qatar. 1300 + 300 food, total 1600 QAR. 8 hours only, one off day.\n"
        "2 years contract.",
    ),
)
