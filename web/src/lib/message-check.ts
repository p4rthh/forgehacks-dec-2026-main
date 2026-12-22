export type ScamCheckState = "signs_found" | "no_signs_found" | "could_not_check";
export type ScamCheckOrigin = "SameDeal" | "Kariaa";
export type ScamCheckSeverity = "low" | "elevated" | "high";

export interface ScamCheckWarning {
  origin: ScamCheckOrigin;
  code: string;
  severity: ScamCheckSeverity;
  /** "missing_information": the message leaves something out. Show it apart from the warning signs. */
  kind: "warning_sign" | "missing_information";
  quote: string;
  /** "no_line": a missing-information sign with no line to quote; `quote` is empty. */
  quote_source: "original_message" | "english_translation" | "no_line";
  source?: { title: string; url: string; quote: string };
}

export interface MessageCheckResult {
  state: ScamCheckState;
  consent_given: boolean;
  kariaa_status: "not_sent" | "checked" | "could_not_check";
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

function isResult(value: unknown): value is MessageCheckResult {
  if (!value || typeof value !== "object") return false;
  const result = value as Partial<MessageCheckResult>;
  return (
    (result.state === "signs_found" || result.state === "no_signs_found" || result.state === "could_not_check") &&
    typeof result.consent_given === "boolean" &&
    (result.kariaa_status === "not_sent" || result.kariaa_status === "checked" || result.kariaa_status === "could_not_check") &&
    Array.isArray(result.warnings) && typeof result.no_signs_notice === "string" &&
    typeof result.privacy_notice === "string"
  );
}

/**
 * Send one recruiter message for local rules and, only with consent, Kariaa.
 * The UI must show the privacy notice before setting `consent` to true.
 */
export async function checkRecruiterMessage(
  input: { message: string } | { image: File },
  consent: boolean,
  baseUrl = (process.env.NEXT_PUBLIC_SAMEDEAL_API_URL ?? "").trim().replace(/\/+$/, ""),
): Promise<MessageCheckResult> {
  if (!baseUrl) throw new MessageCheckError("service_not_connected", null);
  const form = new FormData();
  if ("message" in input) form.set("message_text", input.message);
  else form.set("message_file", input.image, input.image.name || "message.png");
  form.set("consent", String(consent));

  let response: Response;
  try {
    response = await fetch(`${baseUrl}/api/message-check`, { method: "POST", body: form });
  } catch {
    throw new MessageCheckError("unreachable", null);
  }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const code = payload && typeof payload === "object" && typeof (payload as { error?: unknown }).error === "string"
      ? (payload as { error: string }).error : "bad_reply";
    throw new MessageCheckError(code, response.status);
  }
  if (!isResult(payload)) throw new MessageCheckError("bad_reply", response.status);
  return payload;
}
