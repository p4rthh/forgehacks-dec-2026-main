import type { Copy, RowKind } from "@/copy";
import type { CheckResult, ComparedFact, ComparisonStatus, Fact, FeeAmount } from "@/lib/api/types";
import { formatValue } from "./format";
import { rowKind } from "./row-kind";

export const STATUS_ORDER: readonly ComparisonStatus[] = ["changed", "missing", "cannot_verify", "same"];
/** Within the changed rows, the ones that hurt the worker come first. */
const KIND_ORDER: RowKind[] = ["worse", "undetermined", "better"];

export interface Term {
  row: ComparedFact;
  kind: RowKind;
  /** How much the recruitment fee is, on the row that says who pays it. */
  fee?: { promise: FeeAmount; contract: FeeAmount };
}

function rank({ row, kind }: Term): number {
  const within = KIND_ORDER.indexOf(kind);
  return STATUS_ORDER.indexOf(row.status) * 10 + (within === -1 ? 0 : within);
}

/** Whether a document gives an amount to show. Zero adds nothing to "No one". */
function hasAmount(payer: Fact, fee: FeeAmount | undefined): fee is FeeAmount {
  if (fee?.status === "read") return fee.value !== null && !(fee.value === 0 && payer.value === "none");
  return fee?.status === "cannot_verify";
}

/**
 * Who pays the recruitment fees, with how much. The service compares the two separately; here they are one row.
 * A changed payer decides the row. Then a changed amount does, and so does any other answer about the amount
 * when the payer is the same, or is in neither document.
 * Unless both papers name the same payer, one amount becoming another is neither better nor worse: it may be someone else's to
 * pay. No fee becoming a fee, or the other way round, is clear either way.
 */
function feeTerm(row: ComparedFact, result: Pick<CheckResult, "recruiter_facts">, stored: boolean): Term {
  const { recruitment_fee_amount: fee, fee_comparison: amounts } = result.recruiter_facts ?? {};
  const kind = rowKind(row, stored);
  if (!fee || !amounts || row.status === "changed") return { row, kind, fee };
  const inPromise = hasAmount(row.promise, fee.promise);
  const inContract = hasAmount(row.contract, fee.contract);
  if (!inPromise && !inContract) return { row, kind, fee };
  if (amounts.status === "changed" || row.status === "same" || kind === "neither") {
    const { status, currency_rounding } = amounts;
    const isClear = row.status === "same" || fee.promise.value === 0 || fee.contract.value === 0;
    const change_direction = status !== "changed" || isClear ? (amounts.change_direction ?? undefined) : "undetermined";
    const asAmount = { ...row, status, change_direction, currency_rounding };
    const promise = { ...row.promise, ...fee.promise };
    const contract = { ...row.contract, ...fee.contract };
    return { row: asAmount, kind: rowKind({ ...asAmount, promise, contract }, stored), fee };
  }
  // One paper names the payer and the other only an amount: neither is missing, and they cannot be compared.
  if ((kind === "omitted" && inContract) || (kind === "contractOnly" && inPromise)) {
    return { row: { ...row, status: "cannot_verify" }, kind: "uncomparable", fee };
  }
  return { row, kind, fee };
}

/** Every term of a result, the most important change first. */
export function sortedTerms(result: Pick<CheckResult, "facts" | "recruiter_facts">, stored = false): Term[] {
  return result.facts
    .map((row) => (row.fact === "recruitment_fees_paid_by" ? feeTerm(row, result, stored) : { row, kind: rowKind(row, stored) }))
    .sort((a, b) => rank(a) - rank(b));
}

/** A promise the contract leaves out matters more than a change for the better. */
const LEADING_KINDS: RowKind[] = ["worse", "undetermined", "omitted", "better"];

/**
 * The one term a result leads with. The result page and the case screens both use this, so the headline stays the
 * same after saving. Undefined when no term differs.
 */
export function leadingTerm(result: Pick<CheckResult, "facts" | "recruiter_facts">, stored = false): Term | undefined {
  const terms = sortedTerms(result, stored);
  return LEADING_KINDS.map((wanted) => terms.find(({ kind }) => kind === wanted)).find((term) => term !== undefined);
}

/** "65,000 INR", or that it cannot be verified. Empty when there is no amount to show. */
export function feeText(t: Copy, payer: Fact, fee: FeeAmount | undefined): string {
  if (!hasAmount(payer, fee)) return "";
  if (fee.status === "cannot_verify") return t.result.short.feeCannotVerify;
  const amount = fee.value!.toLocaleString("en-IN");
  return fee.unit ? `${amount} ${fee.unit}` : t.units.currencyNotRecorded(amount);
}

/** What one document says, in a few words. `fee` is the amount that goes with "who pays the recruitment fees". */
export function sideText(t: Copy, fact: Fact, fee?: FeeAmount): string {
  const amount = feeText(t, fact, fee);
  if (fact.status !== "read" && amount) return t.result.short.feeNoPayer(amount);
  if (fact.status === "not_stated") return fact.fact === "recruitment_fees_paid_by" ? t.result.short.noPayer : t.result.short.notWritten;
  if (fact.status === "cannot_verify") return t.result.short.cannotVerify;
  const text = formatValue(t, fact.fact, fact.value, fact.unit) || t.result.notRecorded;
  return amount ? `${text}, ${amount}` : text;
}

/** The one paper that says who pays the recruitment fees, when the other does not say. */
function onePayer({ row }: Term): "promise" | "contract" | null {
  if (row.fact !== "recruitment_fees_paid_by") return null;
  if (row.promise.status === "read" && row.contract.status === "not_stated") return "promise";
  return row.contract.status === "read" && row.promise.status === "not_stated" ? "contract" : null;
}

/** The short label of a row. */
export function kindText(t: Copy, term: Term): string {
  return term.kind === "omitted" && onePayer(term) ? t.result.onePayer.onlyPromise : t.result.kind[term.kind];
}

/** What a row means, in one or two plain sentences. */
export function explainText(t: Copy, term: Term): string {
  const paper = onePayer(term);
  if (!paper) return t.result.explain[term.kind];
  const payer = t.result.onePayer[paper](sideText(t, term.row[paper]));
  return term.kind === "omitted" || term.kind === "contractOnly" ? payer : `${t.result.explain[term.kind]} ${payer}`;
}
