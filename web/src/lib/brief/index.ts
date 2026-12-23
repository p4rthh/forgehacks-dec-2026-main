// Draft briefs about a case, for a support group. case_agent/ writes them and nothing connects it to
// this site yet, so only the invented demo cases have one (scripts/build-brief-samples.py).
import samples from "./sample-briefs.json";

export interface Brief {
  caseId: string;
  invented: boolean;
  notice: { en: string; hi: string };
  sections: BriefSection[];
}

export interface BriefSection {
  id: string;
  title: { en: string; hi: string };
  lines: { en: string[]; hi: string[] };
}

/** Null when there is no draft for this case. */
export function getBrief(caseId: string): Brief | null {
  const all: Record<string, Brief> = samples;
  return Object.hasOwn(all, caseId) ? all[caseId] : null;
}
