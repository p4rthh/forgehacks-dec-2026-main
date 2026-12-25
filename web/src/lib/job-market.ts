// Talks to POST /api/job-market. Mirrors the result built in api/job_market.py;
// when that file changes, change this one in the same pull request.

export type PayComparisonStatus =
  | "below_typical_range"
  | "within_typical_range"
  | "above_typical_range"
  | "not_enough_data"
  | "could_not_check";

export type JobPostCheckStatus = "signs_found" | "no_signs_found" | "not_checked" | "could_not_check";

/** Why the pay was not compared. "consent_needed" is a normal answer: the worker has not agreed yet. */
export type PayReason =
  | "consent_needed"
  | "no_english_job_title"
  | "too_few_listings"
  | "too_few_links"
  | "different_jobs_in_listings"
  | "no_pay_given"
  | "period_differs"
  | "currency_differs";

export type JobMarketNoticeCode =
  | "sent"
  | "nothing_sent"
  | "consent_needed"
  | "advertised_pay"
  | "jobs_not_checked"
  | "no_signs_is_not_proof";

export interface JobMarketRequest {
  job_title: string | null;
  country: string;
  city?: string;
  monthly_pay?: number;
  currency?: string;
}

export interface JobMarketLink {
  title: string;
  company: string | null;
  place: string | null;
  pay: string | null;
  url: string;
}

export interface JobMarketRange {
  low: number;
  high: number;
  currency: string;
  period: string;
}

export interface JobMarketPay {
  status: PayComparisonStatus;
  reason: PayReason | (string & {}) | null;
  your_monthly_pay: number | null;
  your_currency: string | null;
  listings_found: number | null;
  links: JobMarketLink[];
  range: JobMarketRange | null;
  scope: string | null;
}

export interface JobPostSign {
  code: string;
  quote: string;
}

export interface JobMarketListing {
  title: string;
  company: string | null;
  place: string;
  posted: string | null;
  url: string;
  pay: string | null;
  post_check: {
    status: JobPostCheckStatus;
    signs: JobPostSign[];
  };
}

export interface JobMarketNotice {
  code: JobMarketNoticeCode | (string & {});
  en: string;
  hi: string;
}

export interface JobMarketResult {
  invented: boolean;
  /** Null when nothing was sent: no consent, or no English job title. */
  sent_to_kariaa: { role: string; location: string } | null;
  pay: JobMarketPay;
  jobs: {
    status: "found" | "none_found" | "not_enough_data" | "could_not_check";
    items: JobMarketListing[];
    dropped: number | null;
    more_pending: boolean;
  };
  notices: JobMarketNotice[];
}

export class JobMarketError extends Error {
  constructor(readonly code: string, readonly status: number | null) {
    super(code);
  }
}

const PAY_STATUSES = new Set<string>([
  "below_typical_range",
  "within_typical_range",
  "above_typical_range",
  "not_enough_data",
  "could_not_check",
]);
const JOBS_STATUSES = new Set<string>(["found", "none_found", "not_enough_data", "could_not_check"]);

const POST_CHECK_STATUSES = new Set<string>(["signs_found", "no_signs_found", "not_checked", "could_not_check"]);

type Fields = Record<string, unknown>;

function isFields(value: unknown): value is Fields {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isText(value: unknown): boolean {
  return typeof value === "string";
}

function isTextOrNull(value: unknown): boolean {
  return value === null || typeof value === "string";
}

function isNumberOrNull(value: unknown): boolean {
  return value === null || typeof value === "number";
}

function isListOf(value: unknown, matches: (item: Fields) => boolean): boolean {
  return Array.isArray(value) && value.every((item) => isFields(item) && matches(item));
}

function isPay(pay: unknown): boolean {
  if (!isFields(pay)) return false;
  const range = pay.range;
  return (
    PAY_STATUSES.has(pay.status as string) &&
    // An unknown reason is kept; the status already says that the pay was not compared.
    isTextOrNull(pay.reason) &&
    isNumberOrNull(pay.your_monthly_pay) &&
    isTextOrNull(pay.your_currency) &&
    isNumberOrNull(pay.listings_found) &&
    isListOf(
      pay.links,
      (link) =>
        isText(link.title) &&
        isTextOrNull(link.company) &&
        isTextOrNull(link.place) &&
        isTextOrNull(link.pay) &&
        isText(link.url),
    ) &&
    (range === null ||
      (isFields(range) &&
        typeof range.low === "number" &&
        typeof range.high === "number" &&
        isText(range.currency) &&
        isText(range.period))) &&
    isTextOrNull(pay.scope)
  );
}

function isListing(job: Fields): boolean {
  const check = job.post_check;
  return (
    isText(job.title) &&
    isTextOrNull(job.company) &&
    isText(job.place) &&
    isTextOrNull(job.posted) &&
    isText(job.url) &&
    isTextOrNull(job.pay) &&
    isFields(check) &&
    POST_CHECK_STATUSES.has(check.status as string) &&
    isListOf(check.signs, (sign) => isText(sign.code) && isText(sign.quote))
  );
}

function isResult(value: unknown): value is JobMarketResult {
  if (!isFields(value)) return false;
  const { sent_to_kariaa: sent, jobs } = value;
  return (
    typeof value.invented === "boolean" &&
    (sent === null || (isFields(sent) && isText(sent.role) && isText(sent.location))) &&
    isPay(value.pay) &&
    isFields(jobs) &&
    JOBS_STATUSES.has(jobs.status as string) &&
    isListOf(jobs.items, isListing) &&
    isNumberOrNull(jobs.dropped) &&
    typeof jobs.more_pending === "boolean" &&
    isListOf(value.notices, (notice) => isText(notice.code) && isText(notice.en) && isText(notice.hi))
  );
}

/**
 * Look up advertised pay and similar online jobs via Kariaa.
 * Only `job_title` and location leave the service; never pass worker/recruiter names.
 *
 * `consent` is true only after the worker agreed to send the job title and place to Kariaa.
 * With false, nothing is sent and the answer is a normal result: `sent_to_kariaa` is null,
 * `pay.reason` is "consent_needed", and the notices say what to agree to.
 */
export async function lookupJobMarket(
  input: JobMarketRequest,
  consent: boolean,
  baseUrl = (process.env.NEXT_PUBLIC_SAMEDEAL_API_URL ?? "").trim().replace(/\/+$/, ""),
): Promise<JobMarketResult> {
  if (!baseUrl) throw new JobMarketError("service_not_connected", null);

  let response: Response;
  try {
    response = await fetch(`${baseUrl}/api/job-market`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...input, consent }),
    });
  } catch {
    throw new JobMarketError("unreachable", null);
  }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const code =
      payload && typeof payload === "object" && typeof (payload as { error?: unknown }).error === "string"
        ? (payload as { error: string }).error
        : "bad_reply";
    throw new JobMarketError(code, response.status);
  }
  if (!isResult(payload)) throw new JobMarketError("bad_reply", response.status);
  return payload;
}
