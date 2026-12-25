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
from engine.recruiter import compare_fee_facts
from engine.test_compare import fact, reading as quoted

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


class RoundingAllowanceTests(unittest.TestCase):
    """The allowance is a share of the promised amount, and exactly the allowance is inside it (#109)."""

    def pay(self, promise, promise_unit, contract, contract_unit):
        rows = compare(quoted(fact("basic_pay", promise, promise_unit)),
                       quoted(fact("basic_pay", contract, contract_unit)))
        return verdicts(rows)["basic_pay"]

    def test_exactly_on_the_allowance_is_inside_it(self):
        # 500 SAR is 133.33... USD and 51.59 OMR is 134: exactly half a percent apart.
        self.assertEqual(self.pay(500, "SAR/month", 51.59, "OMR/month"), SAME)
        self.assertEqual(self.pay(51.59, "OMR/month", 500, "SAR/month"), SAME)
        self.assertEqual(self.pay(6000, "SAR/year", 51.59, "OMR/month"), SAME)
        self.assertEqual(self.pay(500, "SAR/month", 51.60, "OMR/month"), BETTER)

    def test_it_is_a_share_of_what_was_promised(self):
        # 1,000.00 and 995.00 USD: 0.50% of the larger figure, 0.502% of the smaller one.
        self.assertEqual(self.pay(1000, "USD/month", 3654.65, "AED/month"), SAME)
        self.assertEqual(self.pay(3654.65, "AED/month", 1000, "USD/month"), BETTER)

    def test_the_fee_follows_the_same_rule(self):
        def fee(amount, unit):
            return {**fact("basic_pay", amount, unit), "fact": "recruitment_fee_amount"}

        def answer(promise, contract):
            row = compare_fee_facts(fee(*promise), fee(*contract))
            return row.get("change_direction") or row["status"]

        self.assertEqual(answer((500, "SAR"), (51.59, "OMR")), SAME)
        self.assertEqual(answer((500, "SAR"), (51.60, "OMR")), WORSE)


if __name__ == "__main__":
    unittest.main()
