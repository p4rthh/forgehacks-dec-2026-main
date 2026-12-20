"""Map verified adverse terms to potential ILO indicators for human review."""

from api.formats import ComparedFact, Indicator, IndicatorSource, WarningSign
from engine.compare import passport_retained, worker_pays_fee

ILO_PDF = (
    "https://www.ilo.org/sites/default/files/2025-11/"
    "ILO%20Indicators%20of%20Forced%20Labour%202025.pdf"
)
ILO_TITLE = "ILO indicators of forced labour, 2025 revised edition"

INDICATOR_SOURCES: dict[Indicator, IndicatorSource] = {
    "deception": {
        "title": f"{ILO_TITLE}, section 3.2",
        "url": f"{ILO_PDF}#page=5",
        "quote": "False promises may concern not only wages and working conditions",
    },
    "retention_of_identity_documents": {
        "title": f"{ILO_TITLE}, section 3.7",
        "url": f"{ILO_PDF}#page=10",
        "quote": "at any time, without needing prior approval",
    },
    "debt_bondage": {
        "title": f"{ILO_TITLE}, section 3.9",
        "url": f"{ILO_PDF}#page=12",
        "quote": "No recruitment fees or related costs",
    },
}


def _indicator(item: ComparedFact) -> Indicator | None:
    name, contract = item["fact"], item["contract"]
    baseline_uncertain = item["status"] in ("missing", "cannot_verify")
    worse = item.get("change_direction") == "worse"
    if worse or baseline_uncertain:
        if name == "passport_kept_by_employer" and passport_retained(contract):
            return "retention_of_identity_documents"
        if name == "recruitment_fees_paid_by" and worker_pays_fee(contract):
            return "debt_bondage"
    if worse or (name == "job_title" and item["status"] == "changed"):
        return "deception"
    return None


def warning_signs(comparisons: list[ComparedFact]) -> list[WarningSign]:
    """Return potential indicators for verified adverse terms and material job changes."""
    warnings: list[WarningSign] = []
    for item in comparisons:
        indicator = _indicator(item)
        if indicator is not None:
            warnings.append({
                "fact": item["fact"],
                "indicator": indicator,
                "source": dict(INDICATOR_SOURCES[indicator]),
            })
    return warnings
