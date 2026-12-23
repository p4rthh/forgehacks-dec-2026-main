import type { ComparedFact } from "./api/types";
import { CASE_COUNTRIES } from "./momen/types";

/** Where similar jobs can be looked up (api/job_market.py). */
export const JOB_COUNTRIES = [...CASE_COUNTRIES, "BH", "IN"] as const;
export type JobCountry = (typeof JOB_COUNTRIES)[number];

const BY_CURRENCY: Record<string, JobCountry> = { SAR: "SA", AED: "AE", QAR: "QA", KWD: "KW", OMR: "OM", BHD: "BH" };

/** The country whose currency the contract pays in. A first choice in a list the person can change. */
export function likelyCountry(facts: readonly ComparedFact[]): JobCountry | null {
  for (const name of ["basic_pay", "total_pay", "allowances"]) {
    const unit = facts.find((row) => row.fact === name)?.contract.unit;
    const country = unit && BY_CURRENCY[unit.slice(0, 3).toUpperCase()];
    if (country) return country;
  }
  return null;
}
