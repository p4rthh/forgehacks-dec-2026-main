export type PayComparisonStatus =
  | "below_typical_range"
  | "within_typical_range"
  | "above_typical_range"
  | "not_enough_data"
  | "could_not_check";

export type JobPostCheckStatus = "signs_found" | "no_signs_found" | "not_checked" | "could_not_check";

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
  reason: string | null;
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
  code: string;
  en: string;
  hi: string;
}

export interface JobMarketResult {
  invented: boolean;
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

function isResult(value: unknown): value is JobMarketResult {
  if (!value || typeof value !== "object") return false;
  const result = value as Partial<JobMarketResult>;
  return (
    typeof result.invented === "boolean" &&
    (result.sent_to_kariaa === null ||
      (typeof result.sent_to_kariaa === "object" &&
        result.sent_to_kariaa !== null &&
        typeof result.sent_to_kariaa.role === "string" &&
        typeof result.sent_to_kariaa.location === "string")) &&
    Boolean(result.pay && typeof result.pay === "object" && PAY_STATUSES.has(result.pay.status)) &&
    Boolean(
      result.jobs &&
        typeof result.jobs === "object" &&
        JOBS_STATUSES.has(result.jobs.status) &&
        Array.isArray(result.jobs.items),
    ) &&
    Array.isArray(result.notices)
  );
}

/**
 * Look up advertised pay and similar online jobs via Kariaa.
 * Only `job_title` and location leave the service; never pass worker/recruiter names.
 */
export async function lookupJobMarket(
  input: JobMarketRequest,
  baseUrl = (process.env.NEXT_PUBLIC_SAMEDEAL_API_URL ?? "").trim().replace(/\/+$/, ""),
): Promise<JobMarketResult> {
  if (!baseUrl) throw new JobMarketError("service_not_connected", null);

  let response: Response;
  try {
    response = await fetch(`${baseUrl}/api/job-market`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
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
