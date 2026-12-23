import type { FactName, FactValue } from "@/lib/api/types";

/**
 * The two papers on the home page: every term the check compares, in its order, with the values of the invented demo
 * case in testset/demo/expected.json. e2e/page.spec.ts fails if the two no longer agree.
 */
export type ExampleTerm = {
  fact: FactName;
  offer: { value: FactValue; unit: string | null };
  contract: { value: FactValue; unit: string | null };
  changed?: true;
  /** Not printed in the offer. The check adds the pay up. */
  addedUp?: true;
};

const both = (fact: FactName, value: FactValue, unit: string | null = null): ExampleTerm => ({ fact, offer: { value, unit }, contract: { value, unit } });

export const EXAMPLE_TERMS: readonly ExampleTerm[] = [
  { fact: "basic_pay", offer: { value: 2200, unit: "SAR/month" }, contract: { value: 1600, unit: "SAR/month" }, changed: true },
  { fact: "allowances", offer: { value: "free housing", unit: null }, contract: { value: 600, unit: "SAR/month" }, changed: true },
  { ...both("total_pay", 2200, "SAR/month"), addedUp: true },
  both("daily_hours", 8, "hours/day"),
  both("days_off", 1, "days/week"),
  { fact: "job_title", offer: { value: "AC Technician", unit: null }, contract: { value: "Air Conditioning Technician", unit: null } },
  both("contract_length_months", 24, "months"),
  both("probation_days", 90, "days"),
  { fact: "recruitment_fees_paid_by", offer: { value: "none", unit: null }, contract: { value: "worker", unit: null }, changed: true },
  both("passport_kept_by_employer", false),
  both("deductions_permitted", false),
];
