// Data shapes the screens use. The shared ones mirror api/formats.py exactly;
// when that file changes, change this one in the same pull request.
// Only CheckInput and the error classes at the bottom belong to the web app.

export const FACT_NAMES = [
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
] as const;

export type FactName = (typeof FACT_NAMES)[number];
export type FactValue = number | string | boolean | null;
export type ReadStatus = "read" | "not_stated" | "cannot_verify";
export type ComparisonStatus = "same" | "changed" | "missing" | "cannot_verify";
export type DocumentLanguage = "en" | "hi" | "ar";
export type ReadingState = "waiting" | "reading" | "done";
export type CaseStatus = "new" | "in_review";
export type Indicator =
  | "deception"
  | "retention_of_identity_documents"
  | "withholding_of_wages"
  | "debt_bondage"
  | "excessive_overtime";

export interface Fact {
  fact: FactName;
  status: ReadStatus;
  value: FactValue;
  unit: string | null;
  source_text: string | null;
  page: number | null;
  reading_a: FactValue;
  reading_b: FactValue;
  /** True when code calculated the value from other facts instead of reading it. */
  worked_out?: boolean;
}

export interface QualityIssue {
  code: "low_resolution" | "glare_detected" | "unreadable_file";
  page: number;
  message: string;
  details: Record<string, unknown>;
}

export interface QualityReport {
  needs_retake: boolean;
  page_count: number;
  issues: QualityIssue[];
}

/** Reader output passed to the engine. The app never receives this shape. */
export interface DocumentReading {
  language_hint: DocumentLanguage;
  page_count: number;
  model_a: string;
  model_b: string;
  quality: QualityReport;
  facts: Fact[];
  notes: string[];
}

export interface CurrencyRounding {
  rate_date: string;
  allowance_percent: number;
  change_percent: number;
}

export type ChangeDirection = "worse" | "better" | "undetermined";

/**
 * For "missing", read both nested read statuses before choosing a label.
 * Only promise=read and contract=not_stated is a contract omission.
 * Both not_stated means neither document states the fact.
 * promise=not_stated and contract=read is a term only the contract has.
 */
export interface ComparedFact {
  fact: FactName;
  status: ComparisonStatus;
  promise: Fact;
  contract: Fact;
  /** Present on "changed" rows. */
  change_direction?: ChangeDirection;
  /** Present on "same" rows that only differ by currency conversion. */
  currency_rounding?: CurrencyRounding;
}

export interface IndicatorSource {
  title: string;
  url: string;
  quote: string;
}

export interface WarningSign {
  fact: FactName;
  indicator: Indicator | null;
  source: IndicatorSource | null;
}

export interface DocumentInfo {
  language: DocumentLanguage;
  text: string;
}

export interface Documents {
  promise: DocumentInfo;
  contract: DocumentInfo;
}

export interface Example {
  workerName: string;
  documents: Documents;
}

export interface CheckStarted {
  id: string;
}

export interface CheckProgress {
  id: string;
  invented: boolean;
  /** Straight from the original language. */
  reading_a: ReadingState;
  /** Through an English translation. */
  reading_b: ReadingState;
  /** Web app only: how much of the documents has left this device, 0 to 1. Absent once all of it has. */
  sent?: number;
}

export interface CheckResult {
  id: string;
  invented: boolean;
  documents: Documents;
  facts: ComparedFact[];
  warnings: WarningSign[];
  /** Only what the app shows of it: how much the recruitment fee is, and whether that changed. */
  recruiter_facts?: {
    recruitment_fee_amount?: { promise: FeeAmount; contract: FeeAmount };
    fee_comparison?: { status: ComparisonStatus; change_direction?: ChangeDirection | null; currency_rounding?: CurrencyRounding };
    [other: string]: unknown;
  };
}

/** An amount of money paid once, for example 65,000 INR. */
export type FeeAmount = Omit<Fact, "fact">;

export interface CaseSummary {
  id: string;
  invented: boolean;
  workerName: string;
  openedOn: string;
  status: CaseStatus;
  changedCount: number;
  warningCount: number;
}

export interface RecruiterMatch {
  caseId: string;
  openedOn: string;
  changedFacts: FactName[];
}

/** Private to the support group. Never part of a CheckResult. */
export interface RecruiterHistory {
  recruiterName: string;
  matches: RecruiterMatch[];
}

export interface CaseRecord extends CaseSummary {
  result: CheckResult;
  recruiter: RecruiterHistory;
}

export type CheckInput =
  | { kind: "example" }
  | { kind: "upload"; promise: { text: string } | { image: File }; contract: File };

/** Thrown when no service is connected to read the user's own documents. */
export class ReaderNotConnectedError extends Error {}

/**
 * Every error code POST /api/checks can send, copied from the table in api/README.md.
 * `npm run error-codes:check` fails if the two lists differ.
 */
export const SERVICE_CODES = [
  "invalid_request_length",
  "invalid_multipart",
  "empty_request",
  "missing_contract_file",
  "exactly_one_promise_required",
  "empty_file",
  "empty_promise_text",
  "invalid_promise_text",
  "text_too_long",
  "origin_refused",
  "cors_preflight_refused",
  "not_found",
  "payload_too_large",
  "file_too_large",
  "image_size_limit",
  "unsupported_media_type",
  "unsupported_file_type",
  "office_file",
  "invalid_image",
  "invalid_pdf",
  "pdf_too_slow",
  "password_protected_pdf",
  "too_many_pages",
  "not_a_contract",
  "no_terms_in_promise",
  "needs_retake",
  "rate_limited",
  "daily_limit_reached",
  "reader_failed",
  "reader_not_connected",
  "service_busy",
  "timeout",
] as const;
export type ServiceCode = (typeof SERVICE_CODES)[number];

export function isServiceCode(value: string): value is ServiceCode {
  return (SERVICE_CODES as readonly string[]).includes(value);
}

export type RetakeDocument = "promise" | "contract";

/** Why a photo is sent back: `details.reason` of a quality issue. `retake-reasons:check` keeps this whole. */
export const RETAKE_REASONS = ["too_small", "too_dark", "glare", "blurry", "cut_off", "page_missing"] as const;
export type RetakeReason = (typeof RETAKE_REASONS)[number];

export interface RetakeIssue {
  code: QualityIssue["code"] | (string & {});
  document: RetakeDocument;
  page: number;
  message: string;
  details?: Record<string, unknown>;
}

/**
 * What went wrong with a call to the real service, in terms the screen can word.
 * Either a code the service sent, or something only this app can tell:
 * - unreachable: no answer at all (service off, or it refused this website's origin);
 * - badReply: an answer that is not a check result;
 * - unknown: an error with a code this app has no wording for, or no code.
 */
export type ServiceProblem = ServiceCode | "unreachable" | "badReply" | "unknown";

/** Thrown by the real client. `code` and `status` are shown to help whoever runs the service. */
export class ServiceError extends Error {
  constructor(
    readonly problem: ServiceProblem,
    readonly status: number | null = null,
    readonly code: string | null = null,
    readonly issues: readonly RetakeIssue[] = [],
  ) {
    super(problem);
  }
}
