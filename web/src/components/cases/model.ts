import type { ComparedFact, FactName, WarningSign } from "@/lib/api/types";
import { api } from "@/lib/api/client";
import { momen, MomenError, recruiterKey, type CaseCountry, type HandlingStatus, type SavedCaseDetail, type SharedCase } from "@/lib/momen";

/** One case as the screens show it, wherever it came from. */
export interface CaseView {
  id: string;
  /** The number Momen knows it by. Null for the built-in invented cases, which cannot be changed. */
  savedId: number | null;
  date: string;
  /** Null when it is not known. */
  country: CaseCountry | null;
  contractLanguage: SavedCaseDetail["contractLanguage"];
  status: HandlingStatus;
  invented: boolean;
  shared: boolean;
  facts: ComparedFact[];
  warnings: WarningSign[];
  recruiter_facts?: SavedCaseDetail["recruiter_facts"];
  changedCount: number;
  warningCount: number;
}

/** Another shared case that may name the same recruiter. Something to check, never proof. */
export interface PossibleMatch {
  id: string;
  date: string;
  changed: FactName[];
}

export interface SharedView extends CaseView {
  recruiter: { name: string; licence: string };
  matches: PossibleMatch[];
}

/** Terms where either document could not be read. */
export function unreadCount(facts: ComparedFact[]): number {
  return facts.filter((f) => [f.status, f.promise.status, f.contract.status].includes("cannot_verify")).length;
}

function fromMomen(item: SavedCaseDetail): CaseView {
  return {
    id: String(item.id),
    savedId: item.id,
    date: item.openedOn,
    country: item.country,
    contractLanguage: item.contractLanguage,
    status: item.status,
    invented: item.invented,
    shared: item.sharedAt !== null,
    facts: item.facts,
    warnings: item.warnings,
    recruiter_facts: item.recruiter_facts,
    changedCount: item.changedCount,
    warningCount: item.warningCount,
  };
}

const changedFacts = (facts: ComparedFact[]) => facts.filter((f) => f.status === "changed").map((f) => f.fact);

/** The same name or licence, spelled the way the client compares them. */
function sameRecruiter(a: SharedCase, b: SharedCase): boolean {
  const same = (x: string, y: string) => recruiterKey(x) !== "" && recruiterKey(x) === recruiterKey(y);
  return same(a.recruiter.name, b.recruiter.name) || same(a.recruiter.licence, b.recruiter.licence);
}

export async function loadMine(): Promise<CaseView[]> {
  return (await momen!.listMine()).map(fromMomen);
}

/** Every shared case. Without accounts, the built-in invented ones. */
export async function loadShared(): Promise<SharedView[]> {
  if (momen) {
    const all = await momen.listShared();
    return all.map((item) => ({
      ...fromMomen(item),
      recruiter: item.recruiter,
      matches: all
        .filter((other) => other.id !== item.id && sameRecruiter(item, other))
        .map((other) => ({ id: String(other.id), date: other.openedOn, changed: changedFacts(other.facts) })),
    }));
  }
  const demo = await Promise.all((await api.listCases()).map((c) => api.getCase(c.id)));
  return demo.flatMap((c) =>
    c
      ? [
          {
            id: c.id,
            savedId: null,
            date: c.openedOn,
            country: null,
            contractLanguage: c.result.documents.contract.language,
            status: c.status === "new" ? ("new" as const) : ("in_progress" as const),
            invented: c.invented,
            shared: true,
            facts: c.result.facts,
            warnings: c.result.warnings,
            changedCount: c.changedCount,
            warningCount: c.warningCount,
            recruiter: { name: c.recruiter.recruiterName, licence: "" },
            matches: c.recruiter.matches.map((m) => ({ id: m.caseId, date: m.openedOn, changed: m.changedFacts })),
          },
        ]
      : [],
  );
}

export type OpenedCase =
  | { as: "worker"; view: CaseView }
  // `related` are the other shared cases that may name the same recruiter, for the brief.
  | { as: "support"; view: SharedView; related: SharedView[] }
  | null;

/** A shared case for the support group; otherwise the person's own. Null when it is not theirs to see. */
export async function loadCase(id: string): Promise<OpenedCase> {
  if (momen && !momen.session()) throw new MomenError("signed_out");
  if (!momen || momen.session()?.isSupport) {
    // A helper who shared a case of their own still needs its sharing switch and delete.
    const [shared, own] = await Promise.allSettled([loadShared(), momen ? loadMine() : []]);
    const mine = own.status === "fulfilled" && own.value.find((c) => c.id === id);
    if (mine) return { as: "worker", view: mine };
    // Their own case opens even if the shared list did not. Anything else needs both answers.
    if (own.status === "rejected") throw own.reason;
    if (shared.status === "rejected") throw shared.reason;
    const view = shared.value.find((c) => c.id === id);
    if (view) {
      const related = shared.value.filter((c) => view.matches.some((m) => m.id === c.id));
      return { as: "support", view, related };
    }
  }
  if (!momen || !/^\d{1,15}$/.test(id)) return null;
  const mine = await momen.getCase(Number(id));
  return mine ? { as: "worker", view: fromMomen(mine) } : null;
}
