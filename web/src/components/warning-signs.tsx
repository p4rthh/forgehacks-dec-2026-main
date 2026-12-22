"use client";

import type { FactName, Indicator, WarningSign } from "@/lib/api/types";
import { pageOfSource } from "./format";
import { useLanguage } from "./language";
import styles from "./warning-signs.module.css";

type Sign = WarningSign & { indicator: Indicator; facts: FactName[] };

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

/** The warning signs of a result, each with its published source. Nothing at all when there are none. */
export function WarningSigns({ warnings }: { warnings: readonly WarningSign[] }) {
  const { t } = useLanguage();
  const signs = groupedSigns(warnings);
  if (!signs.length) return null;

  return (
    <section>
      <h2>{t.warning.heading}</h2>
      <p className={styles.help}>{t.warning.notProof}</p>
      <ul className={styles.signs}>
        {signs.map((sign, index) => (
          <li key={index} className={`card ${styles.sign}`} data-indicator={sign.indicator} data-facts={sign.facts.join(" ")}>
            <h3 className={styles.name}>{t.warning.indicator[sign.indicator].name}</h3>
            <p>{t.warning.indicator[sign.indicator].text}</p>
            <p className={styles.where}>{sign.facts.map((fact) => t.facts[fact]).join(" · ")}</p>
            {sign.source && <Source source={sign.source} />}
          </li>
        ))}
      </ul>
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
