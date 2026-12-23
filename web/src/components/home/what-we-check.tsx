"use client";

import { formatValue } from "@/components/format";
import { useLanguage } from "@/components/language";
import { EXAMPLE_TERMS } from "./example-terms";
import styles from "./what-we-check.module.css";

const CHANGED = EXAMPLE_TERMS.filter((term) => term.changed).length;

/** The same terms in an offer and in a contract, and the fox between them, on top of the headline. It marks each line it has read with `data-lit`. The papers stay in place while the scroll does the reading. */
export function WhatWeCheck() {
  const { t } = useLanguage();
  const { what, checks, film } = t.home;

  const paper = (side: "offer" | "contract") => (
    <article className={styles.paper} data-paper={side} aria-label={checks[side]}>
      <h3 className={styles.name}>{checks[side]}</h3>
      <dl className={styles.terms}>
        {EXAMPLE_TERMS.map(({ fact, changed, addedUp, [side]: { value, unit } }) => (
          <div key={fact} className={styles.term} data-term={fact} data-changed={changed}>
            <dt className={styles.what}>{addedUp && side === "offer" ? `${t.facts[fact]}, ${checks.addedUp}` : t.facts[fact]}</dt>
            <dd className={styles.value}>
              <span className={styles.mark}>{formatValue(t, fact, value, unit)}</span>
              {side === "contract" && <span className={styles.told}> ({changed ? checks.changed : checks.same})</span>}
            </dd>
          </div>
        ))}
      </dl>
      <p className={styles.foot}>
        <span>{film.invented}</span>
        {side === "contract" && <span className={styles.tally}>{checks.tally(CHANGED, EXAMPLE_TERMS.length - CHANGED)}</span>}
      </p>
    </article>
  );

  return (
    <section className={styles.section} aria-labelledby="check-title">
      <div id="what-we-check" className={styles.track}>
        <div className={styles.screen} data-screen="">
          <div className={styles.text}>
            <h2 id="check-title" className={styles.title}>
              {what}
            </h2>
            <p className={styles.line}>{checks.line}</p>
          </div>
          {paper("offer")}
          {paper("contract")}
          <div className={styles.spot} data-fox="check" aria-hidden="true" />
        </div>
      </div>
    </section>
  );
}
