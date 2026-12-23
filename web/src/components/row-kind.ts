import type { RowKind } from "@/copy";
import type { ComparedFact, Fact } from "@/lib/api/types";

/** What a stored case cannot say: why a part could not be verified. */
function cannotVerifyKind(row: ComparedFact, stored: boolean): RowKind {
  const unsure = [row.promise, row.contract].filter((fact) => fact.status === "cannot_verify");
  // Both documents were read, but the engine could not order the two values.
  if (unsure.length === 0) return "uncomparable";
  if (stored) return "notSaved";
  return unsure.some(readingsDisagree) ? "disagree" : "unreadable";
}

/** Two readings that differ, including one that found nothing. */
export function readingsDisagree(fact: Pick<Fact, "reading_a" | "reading_b">): boolean {
  return fact.reading_a !== fact.reading_b;
}

/** Picks the one case a row is, so each is worded on its own. */
export function rowKind(row: ComparedFact, stored: boolean): RowKind {
  switch (row.status) {
    case "changed":
      return row.change_direction === "worse" || row.change_direction === "better"
        ? row.change_direction
        : "undetermined";
    case "same":
      return row.currency_rounding ? "rounding" : "same";
    case "cannot_verify":
      return cannotVerifyKind(row, stored);
    case "missing":
      // Only promise=read and contract=not_stated is a contract omission (api/formats.py).
      if (row.promise.status === "read") return "omitted";
      return row.contract.status === "read" ? "contractOnly" : "neither";
  }
}
