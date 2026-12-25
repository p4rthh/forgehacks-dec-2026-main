"use client";

import type { FactName, Indicator, WarningSign } from "@/lib/api/types";
import { pageOfSource } from "./format";
import { useLanguage } from "./language";
import styles from "./warning-signs.module.css";

export type Sign = WarningSign & { indicator: Indicator; facts: FactName[] };

/** One entry a sign, with every term it was seen in. A warning with no indicator says nothing the worker can use. */
export function groupedSigns(warnings: readonly WarningSign[]): Sign[] {
  const signs = new Map<string, Sign>();
  for (const warning of warnings) {
    const { indicator, source, fact } = warning;
    if (!indicator) continue;
    const key = `${indicator} ${source?.url ?? ""} ${source?.quote ?? ""}`;
    const sign = signs.get(key);
    if (sign) sign.facts.push(fact);
    else signs.set(key, { ...warning, indicator, facts: [fact] });
  }
  return [...signs.values()];
}

/** One sign in full: what it means, that it is not proof, and its published source. */
export function SignText({ sign }: { sign: Sign }) {
  const { t } = useLanguage();
  const { name, text } = t.warning.indicator[sign.indicator];
  return (
    <section className={styles.sign} data-indicator={sign.indicator} data-facts={sign.facts.join(" ")}>
      <h3>
        {t.warning.title}: {name}
      </h3>
      {sign.facts.length > 1 && <p className={styles.where}>{sign.facts.map((fact) => t.facts[fact]).join(" · ")}</p>}
      <p>
        {text} {t.warning.notProof}
      </p>
      {sign.source && <Source source={sign.source} />}
    </section>
  );
}

function Source({ source }: { source: NonNullable<WarningSign["source"]> }) {
  const { t } = useLanguage();
  const page = pageOfSource(source.url);
  return (
    <div className={styles.source}>
      <blockquote lang="en" dir="ltr" aria-label={t.warning.quoteLabel}>
        {source.quote}
      </blockquote>
      <p>
        {t.warning.source}:{" "}
        <a href={source.url} target="_blank" rel="noreferrer">
          {source.title}
        </a>
        {page !== null && <> · {t.warning.page(page)}</>}
      </p>
    </div>
  );
}
