"use client";

import { ArrowIcon } from "@/components/icons";
import { useLanguage } from "@/components/language";
import { formatValue } from "@/components/format";
import type { ComparedFact, Fact } from "@/lib/api/types";
import { leadingTerm } from "@/components/terms";
import { unreadCount, type CaseView } from "./model";
import styles from "./change-line.module.css";

/** What a case comes down to: the term, what was promised, and what the contract says. Amber marks the new value. */
export function ChangeLine({ view, size, as: Name = "h2" }: { view: CaseView; size: "row" | "card" | "page"; as?: "h1" | "h2" | "span" }) {
  const { t } = useLanguage();
  const row = leadingTerm(view, true)?.row;

  if (!row) {
    // Never "no changes" while a term went unread (docs/product-rules.md, rule 3).
    const unread = unreadCount(view.facts);
    const nothing = !view.facts.some((f) => f.status === "same");
    const title = unread ? t.cases.unread(unread) : nothing ? t.cases.nothingCompared : t.cases.noChange;
    const note = unread ? t.cases.unreadNote : nothing ? t.cases.nothingComparedNote : t.cases.noChangeNote;
    return (
      <div className={styles.line} data-size={size}>
        <Name className={styles.plain}>{title}</Name>
        <p className={styles.caution}>{note}</p>
      </div>
    );
  }

  const say = (fact: Fact, other: Fact) => {
    if (fact.status === "not_stated") return fact.fact === "recruitment_fees_paid_by" ? t.result.short.noPayer : t.cases.notWritten;
    if (fact.status === "cannot_verify") return t.result.status.cannot_verify;
    // The unit is said once, by the contract, when both have the same one.
    if (fact === row.promise && typeof fact.value === "number" && other.status === "read" && other.unit === fact.unit) {
      return fact.value.toLocaleString("en-IN");
    }
    return formatValue(t, fact.fact, fact.value, fact.unit) || t.result.notRecorded;
  };

  return (
    <div className={styles.line} data-size={size} data-lead={row.fact}>
      <Name className={styles.term}>{t.facts[row.fact]}</Name>
      <p className={styles.values}>
        <span className={styles.before}>
          <span className="visually-hidden">{t.result.promised}: </span>
          {say(row.promise, row.contract)}
        </span>{" "}
        <span className={styles.arrow}>
          <ArrowIcon />
        </span>{" "}
        <span className={styles.after}>
          <span className="visually-hidden">{t.result.contract}: </span>
          {say(row.contract, row.promise)}
        </span>
      </p>
    </div>
  );
}
