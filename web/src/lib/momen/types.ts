// Shapes of saved cases in Momen (docs/momen.md). The option lists mirror the Momen enums:
// Momen refuses any other value, so change both together.

import type {
  ChangeDirection,
  ComparedFact,
  ComparisonStatus,
  CurrencyRounding,
  DocumentLanguage,
  FactName,
  FeeAmount,
  WarningSign,
} from "../api/types";

export const CASE_COUNTRIES = ["SA", "QA", "KW", "OM", "AE"] as const;
export type CaseCountry = (typeof CASE_COUNTRIES)[number];

export const HANDLING_STATUSES = ["new", "in_progress", "closed"] as const;
export type HandlingStatus = (typeof HANDLING_STATUSES)[number];

/** The only job titles that are saved. Any other title is saved as "other", never as words. */
export const JOB_TITLES = [
  "air_conditioning_technician",
  "air_conditioning_technician_helper",
  "carpenter",
  "chef",
  "cleaner",
  "cook",
  "delivery_driver",
  "domestic_worker",
  "driver",
  "electrician",
  "farm_worker",
  "helper",
  "housekeeper",
  "labourer",
  "mason",
  "painter",
  "plumber",
  "private_driver",
  "salesperson",
  "security_guard",
  "steel_fixer",
  "tailor",
  "truck_driver",
  "waiter",
  "warehouse_worker",
  "welder",
  "other",
] as const;
export type JobTitle = (typeof JOB_TITLES)[number];

export const CURRENCIES = ["AED", "BHD", "INR", "KWD", "OMR", "QAR", "SAR", "USD"] as const;
export type Currency = (typeof CURRENCIES)[number];

export const UNIT_PERIODS = ["day", "week", "month", "year"] as const;
export type UnitPeriod = (typeof UNIT_PERIODS)[number];

/** "working_days" and "off_days" stay apart: 6 working days a week is not 6 days off. */
export const UNIT_MEASURES = ["days", "hours", "months", "years", "weeks", "working_days", "off_days"] as const;
export type UnitMeasure = (typeof UNIT_MEASURES)[number];

export const FACT_CHOICES = [
  "worker",
  "employer",
  "recruiter",
  "shared",
  "none",
  "conditional",
  "free_housing",
] as const;
export type FactChoice = (typeof FACT_CHOICES)[number];

export interface Session {
  accountId: number;
  /** For choosing what to show. Momen decides what is allowed, not this. */
  isSupport: boolean;
  token: string;
}

export interface SavedCase {
  id: number;
  /** ISO date the case was saved (UTC). */
  openedOn: string;
  country: CaseCountry;
  contractLanguage: DocumentLanguage;
  changedCount: number;
  warningCount: number;
  invented: boolean;
  status: HandlingStatus;
  /** When the worker agreed to share it, or null while it is private. */
  sharedAt: string | null;
}

/** The recruitment fee amount in each document and how the two compare, as a result carries them. */
export type SavedFees = {
  recruitment_fee_amount: { promise: FeeAmount; contract: FeeAmount };
  fee_comparison?: { status: ComparisonStatus; change_direction?: ChangeDirection; currency_rounding?: CurrencyRounding };
};

/** A saved comparison. It has no quotes, pages or readings: those are never saved. */
export interface SavedCaseDetail extends SavedCase {
  facts: ComparedFact[];
  warnings: WarningSign[];
  /** Absent on a case saved before fee amounts were kept. */
  recruiter_facts?: SavedFees;
}

/** What a worker agrees to send to the support group with a case. Both parts are optional. */
export interface RecruiterDetails {
  name: string;
  licence: string;
}

/** Support group only. */
export interface SharedCase extends SavedCaseDetail {
  sharedAt: string;
  recruiter: RecruiterDetails;
}

/** Support group only. A match is a lead to check, never proof that it is the same recruiter. */
export interface RecruiterMatch {
  caseId: number;
  openedOn: string;
  changedFacts: FactName[];
  certainty: "possible match";
  matchedOn: ("name" | "licence")[];
}
