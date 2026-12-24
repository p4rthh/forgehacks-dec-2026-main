"""The comparison's rules on thousands of generated pairs (#109).

A longer run is a command: python -m engine.generated_pairs --pairs 100000
"""

from __future__ import annotations

import random
import unittest

from api.formats import FACT_NAMES
from engine.compare import compare
from engine.generated_pairs import (
    BETTER, MISSING, SAME, UNDETERMINED, UNVERIFIED, WORSE, check_fee, pair, reading, run, verdicts,
)

PAIRS = 6000
DIRECTIONS = {WORSE, BETTER}
# Every answer each term can get, so that a generator that stopped making a case is noticed.
REACHABLE = {
    "basic_pay": {SAME, MISSING, UNVERIFIED} | DIRECTIONS,
    "allowances": {SAME, MISSING, UNVERIFIED, UNDETERMINED} | DIRECTIONS,
    "total_pay": {SAME, MISSING, UNVERIFIED, UNDETERMINED} | DIRECTIONS,
    "daily_hours": {SAME, MISSING, UNVERIFIED, UNDETERMINED} | DIRECTIONS,
    "days_off": {SAME, MISSING, UNVERIFIED} | DIRECTIONS,
    "job_title": {SAME, MISSING, UNVERIFIED, UNDETERMINED},
    "contract_length_months": {SAME, MISSING, UNVERIFIED, UNDETERMINED, WORSE},
    "probation_days": {SAME, MISSING, UNVERIFIED} | DIRECTIONS,
    "recruitment_fees_paid_by": {SAME, MISSING, UNVERIFIED, UNDETERMINED} | DIRECTIONS,
    "passport_kept_by_employer": {SAME, MISSING, UNVERIFIED} | DIRECTIONS,
    "deductions_permitted": {SAME, MISSING, UNVERIFIED} | DIRECTIONS,
}


class GeneratedPairTests(unittest.TestCase):
    def test_every_rule_holds_on_every_generated_pair(self):
        found = run(PAIRS, 1)
        self.assertEqual({fault: seeds[:3] for fault, seeds in found.items()}, {})

    def test_the_generator_reaches_every_answer_of_every_term(self):
        seen: dict[str, set[str]] = {name: set() for name in FACT_NAMES}
        for seed in range(1, PAIRS // 2):
            rng = random.Random(seed)
            promise, contract = pair(rng)
            for name, answer in verdicts(compare(reading(rng, promise), reading(rng, contract))).items():
                seen[name].add(answer)
        self.assertEqual(seen, REACHABLE)

    def test_the_fee_rules_on_many_more_pairs(self):
        faults = [fault for seed in range(20_000) for fault in check_fee(random.Random(seed))]
        self.assertEqual(faults[:5], [])


if __name__ == "__main__":
    unittest.main()
