// Talks to POST /api/message-check. Mirrors MessageCheckResult in api/scam_check.py exactly;
// when that file changes, change this one in the same pull request.
// The wording for the screens is in docs/message-check-copy.md.

const STATES = ["signs_found", "no_signs_found", "no_signs_in_translation", "could_not_check"] as const;
/**
 * "no_signs_found" is only for typed English checked as typed. "no_signs_in_translation" is for
 * anything translated and every picture: parts may be missing, so never show it as a clean result.
 */
export type ScamCheckState = (typeof STATES)[number];

const CHECK_STATUSES = ["not_sent", "checked", "could_not_check"] as const;
export type ScamCheckStatus = (typeof CHECK_STATUSES)[number];

const ORIGINS = ["SameDeal", "Kariaa"] as const;
export type ScamCheckOrigin = (typeof ORIGINS)[number];

const SEVERITIES = ["low", "elevated", "high"] as const;
export type ScamCheckSeverity = (typeof SEVERITIES)[number];

const KINDS = ["warning_sign", "missing_information"] as const;
const QUOTE_SOURCES = ["original_message", "english_translation", "no_line"] as const;

/** The codes that have their own wording in docs/message-check-copy.md. Kariaa may send others. */
export const SCAM_CHECK_CODES = [
  "original_passport_demand",
  "passport_line_to_check",
  "upfront_fee_demand",
  "fee_line_to_check",
  "personal_email_address",
  "debt_bondage",
  "retention_of_identity_documents",
  "withholding_of_wages",
  "excessive_overtime",
  "restriction_of_movement",
  "isolation",
  "intimidation_and_threats",
  "deception",
  "upfront_fee",
  "urgency_pressure",
  "no_company_named",
  "im_only_contact",
  "hiring_without_interview",
] as const;
export type ScamCheckCode = (typeof SCAM_CHECK_CODES)[number];

export interface ScamCheckWarning {
  origin: ScamCheckOrigin;
  /** An unknown code is still a sign: show it with the general wording, never drop it. */
  code: ScamCheckCode | (string & {});
  severity: ScamCheckSeverity;
  /** "missing_information": the message leaves something out. Show it apart from the warning signs. */
  kind: (typeof KINDS)[number];
  /** For a picture, "original_message" means the words read from it. */
  quote: string;
  /** "no_line": a sign with no line to quote; `quote` is empty. */
  quote_source: (typeof QUOTE_SOURCES)[number];
  source?: { title: string; url: string; quote: string };
}

export interface MessageCheckResult {
  state: ScamCheckState;
  consent_given: boolean;
  kariaa_status: ScamCheckStatus;
  /** The AI model's reading. "could_not_check": it failed, or named a sign it could not quote. */
  model_status: ScamCheckStatus;
  /** True unless both Kariaa and the model checked the message: only what is listed is known. */
  partial: boolean;
  warnings: ScamCheckWarning[];
  /** Always show this beside an empty warning list; it is never a safety guarantee. */
  no_signs_notice: string;
  /** Always show this with the result: names and other details may remain in what was sent. */
  privacy_notice: string;
}

export class MessageCheckError extends Error {
  constructor(readonly code: string, readonly status: number | null) {
    super(code);
  }
}

function isOneOf(options: readonly string[], value: unknown): boolean {
  return typeof value === "string" && options.includes(value);
}

function isWarning(value: unknown): value is ScamCheckWarning {
  if (!value || typeof value !== "object") return false;
  const warning = value as Partial<ScamCheckWarning>;
  const source: Partial<NonNullable<ScamCheckWarning["source"]>> | null | undefined = warning.source;
  return (
    // Any code is accepted: Kariaa's list can grow.
    typeof warning.code === "string" &&
    typeof warning.quote === "string" &&
    isOneOf(ORIGINS, warning.origin) &&
    isOneOf(SEVERITIES, warning.severity) &&
    isOneOf(KINDS, warning.kind) &&
    isOneOf(QUOTE_SOURCES, warning.quote_source) &&
    (source === undefined ||
      (source !== null &&
        typeof source.title === "string" &&
        typeof source.url === "string" &&
        typeof source.quote === "string"))
  );
}

function isResult(value: unknown): value is MessageCheckResult {
  if (!value || typeof value !== "object") return false;
  const result = value as Partial<MessageCheckResult>;
  return (
    isOneOf(STATES, result.state) &&
    typeof result.consent_given === "boolean" &&
    isOneOf(CHECK_STATUSES, result.kariaa_status) &&
    isOneOf(CHECK_STATUSES, result.model_status) &&
    typeof result.partial === "boolean" &&
    // A warning that cannot be read fails the whole reply: leaving it out would hide a sign.
    Array.isArray(result.warnings) &&
    result.warnings.every(isWarning) &&
    typeof result.no_signs_notice === "string" &&
    typeof result.privacy_notice === "string"
  );
}

/**
 * Check one recruiter message: SameDeal's own rules and, only with consent, the AI model on
 * Adaption and Kariaa. A picture is sent to Adaption as it is, to be read.
 * The UI must show the privacy notice before setting `consent` to true.
 */
export async function checkRecruiterMessage(
  input: { message: string } | { image: File },
  consent: boolean,
  baseUrl = (process.env.NEXT_PUBLIC_SAMEDEAL_API_URL ?? "").trim().replace(/\/+$/, ""),
  /** Ends the wait, and is reported as a timeout. */
  signal?: AbortSignal,
): Promise<MessageCheckResult> {
  if (!baseUrl) throw new MessageCheckError("service_not_connected", null);
  const form = new FormData();
  if ("message" in input) form.set("message_text", input.message);
  else form.set("message_file", input.image, input.image.name || "message.png");
  form.set("consent", String(consent));

  let response: Response;
  try {
    response = await fetch(`${baseUrl}/api/message-check`, { method: "POST", body: form, signal });
  } catch {
    throw new MessageCheckError(signal?.aborted ? "timeout" : "unreachable", null);
  }
  const payload: unknown = await response.json().catch(() => null);
  if (signal?.aborted) throw new MessageCheckError("timeout", null);
  if (!response.ok) {
    const code = payload && typeof payload === "object" && typeof (payload as { error?: unknown }).error === "string"
      ? (payload as { error: string }).error : "bad_reply";
    throw new MessageCheckError(code, response.status);
  }
  if (!isResult(payload)) throw new MessageCheckError("bad_reply", response.status);
  return payload;
}
