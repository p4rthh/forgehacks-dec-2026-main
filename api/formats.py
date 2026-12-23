"""Shared JSON shapes used by the reader, comparison engine and app."""

from typing import Literal, NotRequired, TypedDict, get_args

FactName = Literal[
    "basic_pay", "allowances", "total_pay", "daily_hours", "days_off",
    "job_title", "contract_length_months", "probation_days",
    "recruitment_fees_paid_by", "passport_kept_by_employer", "deductions_permitted",
]
FACT_NAMES: tuple[FactName, ...] = get_args(FactName)
RecruiterFactName = Literal[
    "recruiting_agent_name", "recruiting_agent_license", "recruitment_fee_amount",
]
RECRUITER_FACT_NAMES: tuple[RecruiterFactName, ...] = get_args(RecruiterFactName)
FactValue = int | float | str | bool | None
ReadStatus = Literal["read", "not_stated", "cannot_verify"]
ComparisonStatus = Literal["same", "changed", "missing", "cannot_verify"]
DocumentLanguage = Literal["en", "hi", "ar"]
ReadingState = Literal["waiting", "reading", "done"]
CaseStatus = Literal["new", "in_review"]
Indicator = Literal[
    "deception", "retention_of_identity_documents", "withholding_of_wages",
    "debt_bondage", "excessive_overtime",
]
RuleFlagStatus = Literal["differs_from_rule", "within_published_rule", "cannot_check"]


class Fact(TypedDict):
    fact: FactName
    status: ReadStatus
    value: FactValue
    unit: str | None
    source_text: str | None
    page: int | None
    reading_a: FactValue
    reading_b: FactValue
    # True when code calculated the value from other facts instead of reading it.
    worked_out: NotRequired[bool]


class QualityIssue(TypedDict):
    code: Literal["low_resolution", "glare_detected", "unreadable_file"]
    page: int
    message: str
    details: dict[str, object]


class QualityReport(TypedDict):
    needs_retake: bool
    page_count: int
    issues: list[QualityIssue]


class DocumentReading(TypedDict):
    """Reader output passed to the engine. Local file paths stay in the reader."""

    language_hint: DocumentLanguage
    page_count: int
    model_a: str
    model_b: str
    quality: QualityReport
    facts: list[Fact]
    notes: list[str]


class CurrencyRounding(TypedDict):
    rate_date: str
    allowance_percent: float
    change_percent: float


class ComparedFact(TypedDict):
    """For missing, inspect both nested read statuses before choosing a label.

    Only promise=read and contract=not_stated is a contract omission.
    Both not_stated means neither document states the fact. For contract-only
    terms, promise=not_stated and contract=read.
    """
    fact: FactName
    status: ComparisonStatus
    promise: Fact
    contract: Fact
    change_direction: NotRequired[Literal["worse", "better", "undetermined"]]
    currency_rounding: NotRequired[CurrencyRounding]


class IndicatorSource(TypedDict):
    title: str
    url: str
    quote: str


class WarningSign(TypedDict):
    fact: FactName
    indicator: Indicator | None
    source: IndicatorSource | None


class RuleSource(TypedDict):
    title: str
    url: str
    quote: str
    checked_date: str


class RuleFlag(TypedDict):
    rule_id: str
    country: str
    fact: str
    status: RuleFlagStatus
    contract_says: str
    rule_says: str
    summary: str
    source: RuleSource


class RecruiterFact(TypedDict):
    fact: RecruiterFactName
    status: ReadStatus
    value: FactValue
    unit: str | None
    source_text: str | None
    page: int | None
    reading_a: FactValue
    reading_b: FactValue


class RecruiterFactPair(TypedDict):
    promise: RecruiterFact
    contract: RecruiterFact


class RecruiterFeeComparison(TypedDict):
    fact: Literal["recruitment_fee_amount"]
    status: ComparisonStatus
    promise: RecruiterFact
    contract: RecruiterFact
    change_direction: NotRequired[Literal["worse", "better", "undetermined"]]
    currency_rounding: NotRequired[CurrencyRounding]


class RecruiterFacts(TypedDict):
    """Optional recruiter facts shown as read (never judged or ranked) plus fee comparison."""

    recruiting_agent_name: RecruiterFactPair
    recruiting_agent_license: RecruiterFactPair
    recruitment_fee_amount: RecruiterFactPair
    fee_comparison: RecruiterFeeComparison


class DocumentInfo(TypedDict):
    language: DocumentLanguage
    text: str


class Documents(TypedDict):
    promise: DocumentInfo
    contract: DocumentInfo


class Example(TypedDict):
    workerName: str
    documents: Documents


class CheckStarted(TypedDict):
    id: str


class CheckProgress(TypedDict):
    id: str
    invented: bool
    reading_a: ReadingState
    reading_b: ReadingState


class AgentStep(TypedDict):
    step: int
    action: str
    reason: str
    outcome: str


class AgentTrace(TypedDict):
    """How the agent handled one disputed fact. Fixed wording; no document text."""

    document: Literal["promise", "contract"]
    fact: FactName
    status: Literal["read", "cannot_verify"]
    steps: list[AgentStep]
    new_photo_page: NotRequired[int]


class NextStep(TypedDict):
    """What the worker can do about one unverified fact. Fixed wording; see agent/next_steps.py."""

    document: Literal["promise", "contract"]
    fact: FactName | RecruiterFactName
    action: Literal["retake_page", "check_page", "ask_question", "check_document"]
    page: int | None
    en: str
    hi: str


class CheckResult(TypedDict):
    id: str
    invented: bool
    documents: Documents
    facts: list[ComparedFact]
    warnings: list[WarningSign]
    rule_flags: NotRequired[list[RuleFlag]]
    recruiter_facts: NotRequired[RecruiterFacts]
    # Present only when SAMEDEAL_AGENT=1 and the agent looked at a fact.
    agent_trace: NotRequired[list[AgentTrace]]
    # Present only when SAMEDEAL_AGENT=1 and a fact is "Cannot verify".
    next_steps: NotRequired[list[NextStep]]


class CaseSummary(TypedDict):
    id: str
    invented: bool
    workerName: str
    openedOn: str
    status: CaseStatus
    changedCount: int
    warningCount: int


class RecruiterMatch(TypedDict):
    caseId: str
    openedOn: str
    changedFacts: list[FactName]


class RecruiterHistory(TypedDict):
    recruiterName: str
    matches: list[RecruiterMatch]


class CaseRecord(CaseSummary):
    """Support-group data. Never return this shape from a public check route."""

    result: CheckResult
    recruiter: RecruiterHistory
