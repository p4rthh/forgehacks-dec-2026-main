"""Data shapes for SameDeal document readings, aligned with issue #6 and web/src/lib/api/types.ts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

FACT_NAMES: tuple[str, ...] = (
    "basic_pay",
    "allowances",
    "total_pay",
    "daily_hours",
    "days_off",
    "job_title",
    "contract_length_months",
    "probation_days",
    "recruitment_fees_paid_by",
    "passport_kept_by_employer",
    "deductions_permitted",
)

RECRUITER_FACT_NAMES: tuple[str, ...] = (
    "recruiting_agent_name",
    "recruiting_agent_license",
    "recruitment_fee_amount",
)

ALL_FACT_NAMES: tuple[str, ...] = FACT_NAMES + RECRUITER_FACT_NAMES

ReadStatus = Literal["read", "not_stated", "cannot_verify"]
FactValue = int | float | str | bool | None
ReadMode = Literal["direct_original", "via_english"]


@dataclass(slots=True)
class RawFactExtraction:
    """Single-pass extraction for one fact before dual-reading verification."""

    fact: str
    status: ReadStatus
    value: FactValue = None
    unit: str | None = None
    source_text: str | None = None
    page: int | None = None
    from_header: bool = False
    conditional_only: bool = False

    def __post_init__(self) -> None:
        if self.fact not in ALL_FACT_NAMES:
            raise ValueError(f"Unknown fact name: {self.fact!r}")


@dataclass(slots=True)
class Fact:
    """Verified fact returned by the dual-reading pipeline (issue #6 contract)."""

    fact: str
    status: ReadStatus
    value: FactValue
    unit: str | None
    source_text: str | None
    page: int | None
    reading_a: FactValue
    reading_b: FactValue

    def __post_init__(self) -> None:
        if self.fact not in ALL_FACT_NAMES:
            raise ValueError(f"Unknown fact name: {self.fact!r}")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class QualityIssue:
    """Actionable image/scan quality warning (e.g., low resolution or glare)."""

    code: Literal["low_resolution", "glare_detected", "unreadable_file"]
    page: int
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class QualityReport:
    """Aggregated quality check result across all pages of an input document."""

    needs_retake: bool
    issues: list[QualityIssue] = field(default_factory=list)
    page_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "needs_retake": self.needs_retake,
            "page_count": self.page_count,
            "issues": [asdict(issue) for issue in self.issues],
        }


@dataclass(slots=True)
class DocumentReading:
    """Complete output of reading a promise or contract document (aligned with api/formats.py)."""

    language_hint: str
    page_count: int
    model_a: str
    model_b: str
    quality: QualityReport
    facts: list[Fact]
    notes: list[str] = field(default_factory=list)

    def fact_map(self) -> dict[str, Fact]:
        return {item.fact: item for item in self.facts}

    def to_dict(self) -> dict[str, Any]:
        return {
            "language_hint": self.language_hint,
            "page_count": self.page_count,
            "model_a": self.model_a,
            "model_b": self.model_b,
            "quality": self.quality.to_dict(),
            "facts": [fact.to_dict() for fact in self.facts],
            "notes": list(self.notes),
        }
