// The allow-list between a check result and Momen. Only the columns built here are ever sent:
// enum choices, numbers, booleans and one date. No quotes, document text, files, passport
// numbers, phone numbers or free text. Recruiter details are handled apart, at sharing time only.
// Mirrors api/cases.py (_stored_fact, _recruiter_key).

import { FACT_NAMES } from "../api/types";
import type {
  ChangeDirection,
  CheckResult,
  ComparedFact,
  ComparisonStatus,
  Fact,
  FactName,
  FactValue,
  Indicator,
  IndicatorSource,
  ReadStatus,
  WarningSign,
} from "../api/types";
import { CURRENCIES, FACT_CHOICES, JOB_TITLES, UNIT_MEASURES, UNIT_PERIODS } from "./types";
import type { Currency, FactChoice, JobTitle, RecruiterDetails, UnitMeasure, UnitPeriod } from "./types";

const COMPARISONS = ["same", "changed", "missing", "cannot_verify"] as const;
const READS = ["read", "not_stated", "cannot_verify"] as const;
const DIRECTIONS = ["worse", "better", "undetermined"] as const;
const MONEY_FACTS: readonly FactName[] = ["basic_pay", "allowances", "total_pay"];

const ILO_PDF = "https://www.ilo.org/sites/default/files/2025-11/ILO%20Indicators%20of%20Forced%20Labour%202025.pdf";
const ILO_TITLE = "ILO indicators of forced labour, 2025 revised edition";

/** Copied from engine/warnings.py; a test fails if they drift apart. */
export const INDICATOR_SOURCES: Partial<Record<Indicator, IndicatorSource>> = {
  deception: {
    title: `${ILO_TITLE}, section 3.2`,
    url: `${ILO_PDF}#page=5`,
    quote: "False promises may concern not only wages and working conditions",
  },
  retention_of_identity_documents: {
    title: `${ILO_TITLE}, section 3.7`,
    url: `${ILO_PDF}#page=10`,
    quote: "at any time, without needing prior approval",
  },
  debt_bondage: {
    title: `${ILO_TITLE}, section 3.9`,
    url: `${ILO_PDF}#page=12`,
    quote: "No recruitment fees or related costs",
  },
};
const INDICATORS: readonly Indicator[] = [
  "deception",
  "retention_of_identity_documents",
  "withholding_of_wages",
  "debt_bondage",
  "excessive_overtime",
];

interface SideValues {
  status: ReadStatus;
  number: number | null;
  flag: boolean | null;
  choice: FactChoice | null;
  title: JobTitle | null;
  currency: Currency | null;
  period: UnitPeriod | null;
  measure: UnitMeasure | null;
}
type Side<P extends string> = { [K in keyof SideValues as `${P}_${K}`]: SideValues[K] };

/** One row of the case_fact table, without its link to the case. */
export type FactRow = {
  fact: FactName;
  status: ComparisonStatus;
  change_direction: ChangeDirection | null;
  indicator: Indicator | null;
  rate_date: string | null;
  allowance_percent: number | null;
  change_percent: number | null;
} & Side<"promise"> &
  Side<"contract">;

const SIDE_KEYS = ["status", "number", "flag", "choice", "title", "currency", "period", "measure"] as const;
export const FACT_COLUMNS: readonly (keyof FactRow)[] = [
  "fact",
  "status",
  "change_direction",
  "indicator",
  "rate_date",
  "allowance_percent",
  "change_percent",
  ...SIDE_KEYS.map((key) => `promise_${key}` as const),
  ...SIDE_KEYS.map((key) => `contract_${key}` as const),
];

function oneOf<T extends string>(options: readonly T[], value: unknown): T | null {
  return typeof value === "string" && (options as readonly string[]).includes(value) ? (value as T) : null;
}

function finite(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function words(value: string): string {
  return value.normalize("NFKC").toLowerCase().trim().replace(/\s+/g, " ");
}

/** The same spellings engine/compare.py treats as one job, then only the listed titles. */
export function jobTitleCode(value: FactValue): JobTitle | null {
  if (typeof value !== "string") return null;
  let title = words(value.replace(/[-‐‑–]/g, " ")).replace(/\.+$/, "");
  const ac = /^(?:(?:a\.?\s*c\.?|a\/c|hvac|air conditioner)\s+tech(?:nician)?|aircon(?:\s+tech(?:nician)?)?)(\s+helper)?$/.exec(
    title,
  );
  if (ac) title = `air conditioning technician${ac[1] ? " helper" : ""}`;
  title = title
    .replace(/\b(?:house\s?)?maid\b/g, "domestic worker")
    .replace(/\bhousekeeping\b/g, "housekeeper")
    .replace(/\bsecurity (?:guard|officer)\b/g, "security guard")
    .replace(/\bcleaning worker\b/g, "cleaner")
    .replace(/\bchauffeur(?: driver)?\b/g, "driver")
    .replace(/\bwaitress\b/g, "waiter");
  if (!title) return null;
  return oneOf(JOB_TITLES, title.replace(/ /g, "_")) ?? "other";
}

const FEE_PAYERS: Record<string, FactChoice> = {
  employee: "worker",
  "job seeker": "worker",
  worker: "worker",
  employer: "employer",
  company: "employer",
  recruiter: "recruiter",
  shared: "shared",
  both: "shared",
  none: "none",
  "no fee": "none",
};
const FREE_HOUSING = ["free housing", "free accommodation", "housing provided at no cost"];

function valueColumns(fact: Fact): Pick<SideValues, "number" | "flag" | "choice" | "title"> {
  const out: Pick<SideValues, "number" | "flag" | "choice" | "title"> = {
    number: null,
    flag: null,
    choice: null,
    title: null,
  };
  if (fact.status !== "read") return out;
  const value = fact.value;
  const text = typeof value === "string" ? words(value) : null;
  switch (fact.fact) {
    case "passport_kept_by_employer":
      out.flag = typeof value === "boolean" ? value : null;
      break;
    case "deductions_permitted":
      if (typeof value === "boolean") out.flag = value;
      else if (text === "conditional") out.choice = "conditional";
      break;
    case "recruitment_fees_paid_by": {
      const payer = text?.replace(/\.+$/, "");
      if (payer !== undefined && Object.hasOwn(FEE_PAYERS, payer)) out.choice = FEE_PAYERS[payer];
      break;
    }
    case "job_title":
      out.title = jobTitleCode(value);
      break;
    default:
      if (fact.fact === "allowances" && text !== null && FREE_HOUSING.includes(text)) out.choice = "free_housing";
      else out.number = finite(value);
  }
  return out;
}

function unitColumns(fact: Fact): Pick<SideValues, "currency" | "period" | "measure"> {
  const none = { currency: null, period: null, measure: null };
  const unit = typeof fact.unit === "string" ? words(fact.unit) : "";
  if (MONEY_FACTS.includes(fact.fact)) {
    const money = /^([a-z]{3})\s*(?:\/|per )\s*(month|year)$/.exec(unit);
    const currency = money && oneOf(CURRENCIES, money[1].toUpperCase());
    return currency ? { currency, period: money[2] as UnitPeriod, measure: null } : none;
  }
  const match =
    /^(working days?|off days?|days? off|days?|hours?|h|months?|years?|weeks?)(?:\s*\/\s*| per )?(day|week)?$/.exec(unit);
  if (!match) return none;
  const [, raw, per] = match;
  const measure = raw.startsWith("working")
    ? "working_days"
    : raw.includes("off")
      ? "off_days"
      : raw === "h" || raw.startsWith("hour")
        ? "hours"
        : (`${raw.replace(/s$/, "")}s` as UnitMeasure);
  if (raw === "h" && !per) return none;
  return {
    currency: null,
    period: oneOf(UNIT_PERIODS, per),
    measure: oneOf(UNIT_MEASURES, measure),
  };
}

function side<P extends "promise" | "contract">(prefix: P, fact: Fact): Side<P> {
  const status = oneOf(READS, fact.status) ?? "cannot_verify";
  const values: SideValues = { status, ...valueColumns({ ...fact, status }), ...unitColumns(fact) };
  return Object.fromEntries(SIDE_KEYS.map((key) => [`${prefix}_${key}`, values[key]])) as Side<P>;
}

export interface StrippedResult {
  rows: FactRow[];
  changedCount: number;
  warningCount: number;
}

/** Everything of a result that is saved. Rows that are not one of the 11 facts are dropped. */
export function stripResult(result: Pick<CheckResult, "facts" | "warnings">): StrippedResult {
  const rows = new Map<FactName, FactRow>();
  for (const item of result.facts) {
    const name = oneOf(FACT_NAMES, item.fact);
    const status = oneOf(COMPARISONS, item.status);
    if (!name || !status || item.promise.fact !== name || item.contract.fact !== name || rows.has(name)) continue;
    const rounding = item.currency_rounding;
    const warning = result.warnings.find((w) => w.fact === name && oneOf(INDICATORS, w.indicator));
    rows.set(name, {
      fact: name,
      status,
      change_direction: oneOf(DIRECTIONS, item.change_direction),
      indicator: warning ? warning.indicator : null,
      rate_date: rounding && /^\d{4}-\d{2}-\d{2}$/.test(rounding.rate_date) ? rounding.rate_date : null,
      allowance_percent: finite(rounding?.allowance_percent),
      change_percent: finite(rounding?.change_percent),
      ...side("promise", item.promise),
      ...side("contract", item.contract),
    });
  }
  const list = [...rows.values()];
  return {
    rows: list,
    changedCount: list.filter((row) => row.status === "changed").length,
    warningCount: list.filter((row) => row.indicator !== null).length,
  };
}

function restoreFact(row: FactRow, prefix: "promise" | "contract"): Fact {
  const get = <K extends keyof SideValues>(key: K) => row[`${prefix}_${key}` as keyof FactRow] as SideValues[K];
  const choice = get("choice");
  const title = get("title");
  const number = get("number");
  const currency = get("currency");
  const period = get("period");
  const measure = get("measure");
  let value: FactValue = get("flag");
  if (number !== null) value = Number(number);
  else if (choice !== null) value = choice === "free_housing" ? "free housing" : choice;
  else if (title !== null && title !== "other") value = title.replace(/_/g, " ");
  let unit: string | null = null;
  if (currency !== null) unit = `${currency}/${period}`;
  else if (measure !== null) {
    const name = measure === "working_days" ? "working days" : measure === "off_days" ? "days off" : measure;
    unit = period === null ? name : `${name}/${period}`;
  }
  return {
    fact: row.fact,
    status: get("status"),
    value,
    unit,
    page: null,
    source_text: null,
    reading_a: null,
    reading_b: null,
  };
}

/** Saved rows back into the shapes the comparison screens use. */
export function restoreComparison(rows: readonly FactRow[]): { facts: ComparedFact[]; warnings: WarningSign[] } {
  const ordered = [...rows].sort((a, b) => FACT_NAMES.indexOf(a.fact) - FACT_NAMES.indexOf(b.fact));
  const facts = ordered.map((row) => {
    const entry: ComparedFact = {
      fact: row.fact,
      status: row.status,
      promise: restoreFact(row, "promise"),
      contract: restoreFact(row, "contract"),
    };
    if (row.change_direction !== null) entry.change_direction = row.change_direction;
    if (row.rate_date !== null && row.allowance_percent !== null && row.change_percent !== null) {
      entry.currency_rounding = {
        rate_date: row.rate_date,
        allowance_percent: Number(row.allowance_percent),
        change_percent: Number(row.change_percent),
      };
    }
    return entry;
  });
  const warnings: WarningSign[] = ordered.flatMap((row) =>
    row.indicator === null
      ? []
      : [{ fact: row.fact, indicator: row.indicator, source: INDICATOR_SOURCES[row.indicator] ?? null }],
  );
  return { facts, warnings };
}

// One or two letters and then seven or eight digits, as most passports are numbered.
const PASSPORT = /(?<![a-z])[a-z]{1,2}[ -]?\d{7,8}(?!\d)/i;
/** Eight digits or more, however they are spaced or punctuated: Gulf numbers can be eight. */
const PHONE_IN_NAME = /\d(?:[ ().+\-/]*\d){6,}/;
const WHOLE_PHONE = /^[\d ().+\-/]*$/;
/** A number written with its country code inside other words. */
const DIALLED = /\+\s*\d(?:[ ().\-/]*\d){7,}/;
/** Eight digits run together inside other words. Licence numbers split their parts with "/". */
const DIGIT_RUN = /\d(?:[ ().-]*\d){7,}/;

/** Arabic, Persian and Devanagari digits and every kind of dash, so one spelling is matched. */
function forMatching(value: string): string {
  return value
    .replace(/[\u0660-\u0669]/g, (d) => String(d.charCodeAt(0) - 0x660))
    .replace(/[\u06f0-\u06f9]/g, (d) => String(d.charCodeAt(0) - 0x6f0))
    .replace(/[\u0966-\u096f]/g, (d) => String(d.charCodeAt(0) - 0x966))
    .replace(/\p{Pd}|\u2212/gu, "-");
}

function tidy(value: unknown): string {
  if (typeof value !== "string") return "";
  return value.normalize("NFKC").replace(/\p{C}/gu, " ").replace(/\s+/g, " ").trim();
}

/**
 * The recruiter details as they may be sent. A name or licence that looks as if it holds a phone
 * or passport number is dropped whole. This is a safety net: Momen cannot check it.
 */
export function cleanRecruiter(details: Partial<RecruiterDetails>): RecruiterDetails {
  // Checked before cutting to length, so a number cannot slip through half cut off.
  const name = tidy(details.name);
  const licence = tidy(details.licence);
  const n = forMatching(name);
  const l = forMatching(licence);
  const phoneLicence = DIALLED.test(l) || DIGIT_RUN.test(l) || (WHOLE_PHONE.test(l) && l.replace(/\D/g, "").length >= 8);
  return {
    name: PHONE_IN_NAME.test(n) || PASSPORT.test(n) ? "" : name.slice(0, 120).trim(),
    licence: phoneLicence || PASSPORT.test(l) ? "" : licence.slice(0, 60).trim(),
  };
}

/** What a result says about the recruiter, for the worker to see and correct before sharing. */
export function recruiterDraft(result: unknown): RecruiterDetails {
  type Read = { status?: unknown; value?: unknown };
  type Pair = { promise?: Read; contract?: Read };
  const facts = (result as { recruiter_facts?: Record<string, Pair> } | null)?.recruiter_facts;
  const read = (pair: Pair | undefined) =>
    [pair?.contract, pair?.promise].find((side) => side?.status === "read" && typeof side.value === "string")?.value;
  return cleanRecruiter({
    name: read(facts?.recruiting_agent_name) as string | undefined,
    licence: read(facts?.recruiting_agent_license) as string | undefined,
  });
}

/** api/cases.py _recruiter_key. toUpperCase first stands in for Python's casefold. */
export function recruiterKey(value: string | null | undefined): string {
  return (value ?? "").normalize("NFKC").toUpperCase().toLowerCase().split(/\s+/).filter(Boolean).join(" ");
}
