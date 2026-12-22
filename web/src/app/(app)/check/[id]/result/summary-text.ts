import type { Copy, RowKind } from "@/copy";
import { sideText, sortedTerms } from "@/components/terms";
import { groupedSigns } from "@/components/warning-signs";
import type { CheckResult } from "@/lib/api/types";
import { HELPLINE } from "@/lib/next-steps";

/** The result as plain text, to share, copy or print. Fixed sentences only; no quotes from the documents. */
export function summaryText(t: Copy, result: CheckResult): string {
  const terms = sortedTerms(result);
  const side = (fact: Parameters<typeof sideText>[1]) =>
    sideText(t, fact) + (fact.worked_out ? ` (${t.result.workedOut})` : "");
  const both = ({ row }: (typeof terms)[number]) =>
    `${t.facts[row.fact]}: ${t.result.promised}: ${side(row.promise)} → ${t.result.contract}: ${side(row.contract)}`;
  const nameOnly = ({ row }: (typeof terms)[number]) => t.facts[row.fact];

  const part = (title: string, lines: string[]) => (lines.length ? [[title, ...lines.map((line) => `• ${line}`)].join("\n")] : []);
  const ofKind = (kinds: RowKind[]) => terms.filter(({ kind }) => kinds.includes(kind));
  const compared = terms.some(({ row }) => row.status === "same" || row.status === "changed");
  const changed = ofKind(["worse", "undetermined", "better"]);

  return [
    t.summary.title,
    ...(result.invented ? [t.invented] : []),
    ...part(t.summary.changed, changed.map(both)),
    ...(changed.length ? [] : compared ? [`${t.result.noChange}\n${t.result.noChangeNote}`] : [t.result.nothingCompared]),
    ...part(t.summary.omitted, ofKind(["omitted"]).map(({ row }) => `${t.facts[row.fact]}: ${side(row.promise)}`)),
    ...part(t.summary.contractOnly, ofKind(["contractOnly"]).map(({ row }) => `${t.facts[row.fact]}: ${side(row.contract)}`)),
    ...part(t.summary.cannotVerify, ofKind(["disagree", "unreadable", "uncomparable", "notSaved"]).map(nameOnly)),
    ...part(t.summary.neither, ofKind(["neither"]).map(nameOnly)),
    ...part(t.summary.same, ofKind(["same", "rounding"]).map(both)),
    ...part(
      t.summary.warnings,
      groupedSigns(result.warnings).map(
        ({ indicator, facts, source }) =>
          `${t.warning.indicator[indicator].name} (${facts.map((fact) => t.facts[fact]).join(", ")})` +
          (source ? `. ${t.warning.source}: ${source.title}, ${source.url}` : ""),
      ),
    ),
    `${t.summary.help}: ${HELPLINE.tollFree}. ${t.nextSteps.helpline.overseas} ${HELPLINE.overseas}`,
    t.notAdvice,
  ].join("\n\n");
}
