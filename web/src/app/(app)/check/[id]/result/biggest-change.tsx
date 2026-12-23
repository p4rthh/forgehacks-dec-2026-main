"use client";

import { ArrowIcon } from "@/components/icons";
import { useLanguage } from "@/components/language";
import { sideText, sortedTerms } from "@/components/terms";
import type { CheckResult, ComparedFact, Fact, FeeAmount } from "@/lib/api/types";
import styles from "./result.module.css";

/** The first thing on the result: the most important change, huge. Without a change it says exactly what that means. */
export function BiggestChange({ result }: { result: CheckResult }) {
  const { t } = useLanguage();
  const terms = sortedTerms(result);
  // A promise the contract leaves out matters more than a change for the better.
  const first = (["worse", "undetermined", "omitted", "better"] as const)
    .map((wanted) => terms.find(({ kind }) => kind === wanted))
    .find((term) => term !== undefined);

  if (!first) {
    const compared = terms.some(({ row }) => row.status === "same");
    return (
      <div className={styles.quietResult}>
        <p className={styles.quietTitle}>{compared ? t.result.noChange : t.result.nothingCompared}</p>
        <p className="lead">{compared ? t.result.noChangeNote : t.result.nothingComparedNote}</p>
      </div>
    );
  }

  const { row, kind, fee } = first;
  return (
    <div data-biggest={row.fact}>
      <h2 className={styles.term}>{t.facts[row.fact]}</h2>
      <div className={styles.change}>
        <BigValue label={t.result.promised} fact={row.promise} fee={fee?.promise} />
        <span className={styles.bigArrow}>
          <ArrowIcon />
        </span>
        <BigValue label={t.result.contract} fact={row.contract} fee={fee?.contract} isNew />
      </div>
      <p className={styles.meaning}>{difference(row, t.result) ?? t.result.explain[kind]}</p>
    </div>
  );

  function difference(changed: ComparedFact, words: typeof t.result): string | null {
    const amount = moneyGap(changed);
    if (amount === null) return null;
    const text = sideText(t, { ...changed.contract, value: Math.abs(amount) });
    return amount < 0 ? words.less(text) : words.more(text);
  }
}

/** Contract minus promise, only when both are printed amounts in the same currency and period. */
function moneyGap({ promise, contract }: ComparedFact): number | null {
  if (promise.status !== "read" || contract.status !== "read") return null;
  if (promise.worked_out || contract.worked_out) return null;
  if (typeof promise.value !== "number" || typeof contract.value !== "number") return null;
  if (!promise.unit || promise.unit !== contract.unit || !promise.unit.includes("/")) return null;
  if (!/^[A-Za-z]{3}\/(month|year)$/.test(promise.unit)) return null;
  const gap = Math.round((contract.value - promise.value) * 100) / 100;
  return gap === 0 ? null : gap;
}

function BigValue({ label, fact, fee, isNew = false }: { label: string; fact: Fact; fee?: FeeAmount; isNew?: boolean }) {
  const { t } = useLanguage();
  const text = sideText(t, fact, fee);
  const number = typeof fact.value === "number" && fact.status === "read" ? fact.value.toLocaleString("en-IN") : null;
  // An amount stands alone, huge, with its currency under it. Anything else is words, set smaller when long.
  const money = number !== null && /^[A-Za-z]{3}\//.test(fact.unit ?? "") && text.includes(number);
  const size = money ? "number" : text.length > 26 ? "long" : "words";

  return (
    <div className={styles.big} data-new={isNew || undefined}>
      <p className={styles.bigLabel}>{label}</p>
      <p className={styles.bigValue} data-size={size}>
        {money ? number : text}
        {money && <span className={styles.bigUnit}> {text.replace(number, "").trim()}</span>}
      </p>
      {fact.worked_out && <p className={styles.bigNote}>{t.result.workedOut}</p>}
    </div>
  );
}
