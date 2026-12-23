// Asks our check service for a draft brief about one shared case (POST /api/case-brief, api/case_brief.py).
// Only the fields that address lists are sent. The reply is untrusted: it is checked before any of it is shown.
import type { ComparedFact, Fact, WarningSign } from "../api/types";
import type { Brief, BriefSection } from "./index";

/** What this needs of a shared case. A `SharedView` of the case screens fits. */
export interface BriefCaseData {
  id: string;
  date: string;
  country: string | null;
  contractLanguage: string;
  status: string;
  invented: boolean;
  facts: ComparedFact[];
  warnings: WarningSign[];
  recruiter: { name: string; licence: string };
}

/** The section headings of case_agent/text.py, in the order they are shown; a test fails if they drift. */
export const SECTION_TITLES: Record<string, { en: string; hi: string }> = {
  summary: { en: "Summary", hi: "सारांश" },
  key_changes: { en: "Key changes", hi: "मुख्य बदलाव" },
  warning_signs: { en: "Warning signs to look into", hi: "जाँचने लायक चेतावनी संकेत" },
  pattern: { en: "Pattern across related cases", hi: "जुड़े मामलों में एक जैसा बदलाव" },
  open_questions: { en: "Questions for the worker", hi: "कामगार से पूछने के सवाल" },
  documents: { en: "Documents to ask for", hi: "माँगने वाले दस्तावेज़" },
};

const MAX_MATCHES = 30;
const MAX_REPLY = 512 * 1024;
const MAX_LINES = 200;
const MAX_LINE = 2_000;
const MAX_NOTICE = 4_000;
/** The service writes a saved case by code in well under a second. */
const TIMEOUT_MS = 20_000;

const side = ({ fact, status, value, unit }: Fact) => ({ fact, status, value, unit });

function caseBody(item: BriefCaseData) {
  const { name, licence } = item.recruiter;
  return {
    id: item.id,
    openedOn: item.date,
    country: item.country,
    contractLanguage: item.contractLanguage,
    // Never true unless the case itself says so: a real case is written by code and reaches no model.
    invented: item.invented === true,
    status: item.status,
    facts: item.facts.map((row) => ({
      fact: row.fact,
      status: row.status,
      ...(row.change_direction ? { change_direction: row.change_direction } : {}),
      promise: side(row.promise),
      contract: side(row.contract),
    })),
    warnings: item.warnings.map(({ fact, indicator }) => ({ fact, indicator })),
    ...(name || licence ? { recruiter: { name, licence } } : {}),
  };
}

export function briefRequest(item: BriefCaseData, related: readonly BriefCaseData[]) {
  return { case: caseBody(item), matches: related.slice(0, MAX_MATCHES).map(caseBody) };
}

const object = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const text = (value: unknown, max: number): value is string =>
  typeof value === "string" && value.trim() !== "" && value.length <= max;

/** The draft as the screen shows it, or null when the reply is not one for this case. */
export function readBrief(reply: unknown, item: Pick<BriefCaseData, "id" | "invented">): Brief | null {
  if (!object(reply) || reply.case_id !== item.id || reply.status !== "draft" || reply.approved_by !== null) return null;
  if (typeof reply.invented !== "boolean" || (reply.invented && item.invented !== true)) return null;
  const { notice_en, notice_hi, sections } = reply;
  if (!text(notice_en, MAX_NOTICE) || !text(notice_hi, MAX_NOTICE) || !object(sections)) return null;
  if (!Object.keys(sections).every((name) => Object.hasOwn(SECTION_TITLES, name))) return null;

  const shown: BriefSection[] = [];
  for (const [id, title] of Object.entries(SECTION_TITLES)) {
    const rows = sections[id] ?? [];
    if (!Array.isArray(rows) || rows.length > MAX_LINES) return null;
    const lines = { en: [] as string[], hi: [] as string[] };
    for (const row of rows) {
      if (!object(row) || !text(row.en, MAX_LINE) || !text(row.hi, MAX_LINE)) return null;
      lines.en.push(row.en);
      lines.hi.push(row.hi);
    }
    if (rows.length) shown.push({ id, title, lines });
  }
  // A draft with nothing in it must not look finished.
  if (!shown.length) return null;
  return { caseId: item.id, invented: reply.invented, notice: { en: notice_en, hi: notice_hi }, sections: shown };
}

export type BriefReply = { ok: true; brief: Brief } | { ok: false; offline: boolean };

/** One request. It never throws: anything but a well-formed draft is a failure that can be tried again. */
export async function requestBrief(
  item: BriefCaseData,
  related: readonly BriefCaseData[],
  baseUrl: string,
  { fetcher = fetch, timeoutMs = TIMEOUT_MS }: { fetcher?: typeof fetch; timeoutMs?: number } = {},
): Promise<BriefReply> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), timeoutMs);
  try {
    const response = await fetcher(`${baseUrl}/api/case-brief`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(briefRequest(item, related)),
      signal: stop.signal,
    });
    const body = await response.text();
    if (response.status !== 200 || body.length > MAX_REPLY) return { ok: false, offline: false };
    let reply: unknown;
    try {
      reply = JSON.parse(body);
    } catch {
      return { ok: false, offline: false };
    }
    const brief = readBrief(reply, item);
    return brief ? { ok: true, brief } : { ok: false, offline: false };
  } catch {
    return { ok: false, offline: true };
  } finally {
    clearTimeout(timer);
  }
}
