"""The warning signs a text can show, named after the ILO indicators of forced labour.

The names that api/formats.py already uses are kept as they are, so a result can
sit beside engine/warnings.py output. Three indicators that a single sentence can
show (movement, isolation, threats) are not in that list yet.

Left out on purpose: abuse of vulnerability, physical and sexual violence, and
abusive living conditions. A clause or a recruiter message rarely shows them in
words that can be judged without the surrounding circumstances. A threat of
violence counts as intimidation_and_threats. Finding nothing never rules any of
them out.
"""

from engine.warnings import ILO_PDF, ILO_TITLE


def _source(section: str, page: int) -> dict[str, str]:
    return {"title": f"{ILO_TITLE}, section {section}", "url": f"{ILO_PDF}#page={page}"}


SOURCES = {
    "deception": _source("3.2", 5),
    "restriction_of_movement": _source("3.3", 6),
    "isolation": _source("3.4", 7),
    "intimidation_and_threats": _source("3.6", 9),
    "retention_of_identity_documents": _source("3.7", 10),
    "withholding_of_wages": _source("3.8", 11),
    "debt_bondage": _source("3.9", 12),
    "excessive_overtime": _source("3.11", 14),
}

LABELS = tuple(SOURCES)

# Short forms of guide.md, used in the model prompt.
DEFINITIONS = {
    "deception": (
        "the text itself shows the real job, pay, place or employer differs from what is shown or promised, "
        "or lets the employer alone replace them; a second or blank contract; travelling on a visit visa to work; "
        "telling the worker to hide the truth from officials"
    ),
    "restriction_of_movement": (
        "the worker needs permission to go out or go home, is locked in, has a curfew, must be accompanied, has "
        "an exit permit held back, or cannot leave before the contract ends"
    ),
    "isolation": (
        "phone or SIM taken or banned outside working hours, no contact with family, neighbours, outsiders or other "
        "workers, no visits to a place of worship or community, or a remote site with no phone signal or no way out"
    ),
    "intimidation_and_threats": (
        "a threat of police, deportation, visa cancellation, blacklisting, violence, harm to family or other "
        "punishment, or insults or humiliation, if the worker complains, refuses or leaves"
    ),
    "retention_of_identity_documents": (
        "someone else keeps the worker's original passport, residence card, ID or certificates"
    ),
    "withholding_of_wages": (
        "pay held back, delayed by more than a month, kept until later, paid in goods, the employer keeping the "
        "bank card, or cut for fines, mistakes, damage, food, lodging, tools or recruitment costs"
    ),
    "debt_bondage": (
        "the worker pays a fee or cost to get the job, takes a loan or advance to be repaid from work, or must "
        "pay a bond, deposit or penalty to leave"
    ),
    "excessive_overtime": (
        "12 or more hours a day, more than 60 hours a week, no weekly day off, on call at all hours, compulsory "
        "overtime, or extra hours without extra pay"
    ),
}
