import type { Copy, RowKind } from "@/copy";
import type { CheckResult, ComparedFact, ComparisonStatus, Fact } from "@/lib/api/types";
import { formatValue } from "./format";
import { rowKind } from "./row-kind";

export const STATUS_ORDER: readonly ComparisonStatus[] = ["changed", "missing", "cannot_verify", "same"];
/** Within the changed rows, the ones that hurt the worker come first. */
const KIND_ORDER: RowKind[] = ["worse", "undetermined", "better"];

export interface Term {
  row: ComparedFact;
  kind: RowKind;
}

function rank({ row, kind }: Term): number {
  const within = KIND_ORDER.indexOf(kind);
  return STATUS_ORDER.indexOf(row.status) * 10 + (within === -1 ? 0 : within);
}

/** Every term of a result, the most important change first. */
export function sortedTerms(result: Pick<CheckResult, "facts">, stored = false): Term[] {
  return result.facts.map((row) => ({ row, kind: rowKind(row, stored) })).sort((a, b) => rank(a) - rank(b));
}

/** What one document says, in a few words. */
export function sideText(t: Copy, fact: Fact): string {
  if (fact.status === "not_stated") return t.result.short.notWritten;
  if (fact.status === "cannot_verify") return t.result.short.cannotVerify;
  return formatValue(t, fact.fact, fact.value, fact.unit) || t.result.notRecorded;
}
