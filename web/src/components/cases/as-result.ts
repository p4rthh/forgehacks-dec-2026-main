import type { CheckResult } from "@/lib/api/types";
import type { CaseView } from "./model";

/** A saved case in the shape the comparison shows. The documents themselves are never saved. */
export function asResult(view: CaseView): CheckResult {
  return {
    id: view.id,
    invented: view.invented,
    documents: { promise: { language: "en", text: "" }, contract: { language: view.contractLanguage, text: "" } },
    facts: view.facts,
    warnings: view.warnings,
  };
}
