import type { Copy, RowKind } from "@/copy";
import { feeText, sideText, sortedTerms } from "@/components/terms";
import { groupedSigns } from "@/components/warning-signs";
import type { CheckResult, Fact, FeeAmount } from "@/lib/api/types";
import { HELPLINE } from "@/lib/next-steps";

/** The result as plain text, to share, copy or print. Fixed sentences only; no quotes from the documents. */
export function summaryText(t: Copy, result: CheckResult): string {
  const terms = sortedTerms(result);
  const side = (fact: Fact, fee?: FeeAmount) =>
    sideText(t, fact, fee) + (fact.worked_out ? ` (${t.result.workedOut})` : "");
  const both = ({ row, fee }: (typeof terms)[number]) =>
    `${t.facts[row.fact]}: ${t.result.promised}: ${side(row.promise, fee?.promise)} → ${t.result.contract}: ${side(row.contract, fee?.contract)}`;
  /** Who pays the recruitment fees, and how much, always says both sides: a paper that is silent is not a no. */
  const orBoth = (short: (term: (typeof terms)[number]) => string) => (term: (typeof terms)[number]) =>
    (term.row.fact === "recruitment_fees_paid_by" && term.kind !== "neither") ||
    feeText(t, term.row.promise, term.fee?.promise) ||
    feeText(t, term.row.contract, term.fee?.contract)
      ? both(term)
      : short(term);
  const nameOnly = orBoth(({ row }) => t.facts[row.fact]);

  const part = (title: string, lines: string[]) => (lines.length ? [[title, ...lines.map((line) => `• ${line}`)].join("\n")] : []);
  const ofKind = (kinds: RowKind[]) => terms.filter(({ kind }) => kinds.includes(kind));
  const compared = terms.some(({ row }) => row.status === "same" || row.status === "changed");
  const changed = ofKind(["worse", "undetermined", "better"]);
  const omitted = ofKind(["omitted"]);

  return [
    t.summary.title,
    ...(result.invented ? [t.invented] : []),
    ...part(t.summary.changed, changed.map(both)),
    ...(changed.length || omitted.length ? [] : compared ? [`${t.result.noChange}\n${t.result.noChangeNote}`] : [t.result.nothingCompared]),
    ...part(t.summary.omitted, omitted.map(orBoth(({ row }) => `${t.facts[row.fact]}: ${side(row.promise)}`))),
    ...part(t.summary.contractOnly, ofKind(["contractOnly"]).map(orBoth(({ row }) => `${t.facts[row.fact]}: ${side(row.contract)}`))),
    ...part(t.summary.cannotVerify, ofKind(["disagree", "unreadable", "uncomparable", "notSaved"]).map(nameOnly)),
    ...part(t.summary.neither, ofKind(["neither"]).map(nameOnly)),
    ...part(t.summary.same, ofKind(["same"]).map(both)),
    ...part(t.result.kind.rounding, ofKind(["rounding"]).map(both)),
    ...part(
      t.summary.warnings,
      groupedSigns(result.warnings).map(
        ({ indicator, facts, source }) =>
          `${t.warning.indicator[indicator].name} (${facts.map((fact) => t.facts[fact]).join(", ")})` +
          (source ? `. ${t.warning.source}: ${source.title}, ${source.url}` : ""),
      ),
    ),
    ...(result.warnings.length ? [t.warning.notProof] : []),
    `${t.summary.help}: ${HELPLINE.tollFree}. ${t.nextSteps.helpline.overseas} ${HELPLINE.overseas}`,
    t.notAdvice,
  ].join("\n\n");
}
