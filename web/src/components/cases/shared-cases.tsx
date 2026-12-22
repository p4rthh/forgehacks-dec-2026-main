"use client";

import Link from "next/link";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { Screen } from "@/components/screen";
import { momen } from "@/lib/momen";
import { ChangeLine } from "./change-line";
import type { SharedView } from "./model";
import { showDate } from "./words";
import styles from "./cases.module.css";

/** Every case workers have shared, one line each, for support group staff. */
export function SharedCases({ cases }: { cases: SharedView[] }) {
  const { lang, t } = useLanguage();
  const copy = t.cases;

  return (
    <Screen ground="paper">
      <div className={styles.head}>
        <div>
          <h1>{copy.sharedTitle}</h1>
          <p className="lead">{momen ? copy.sharedIntro : copy.demoIntro}</p>
        </div>
      </div>
      {cases.some((c) => c.invented) && <InventedBanner />}
      {cases.length === 0 ? (
        <div className={styles.none}>
          <h2>{copy.noneSharedTitle}</h2>
          <p>{copy.noneSharedText}</p>
        </div>
      ) : (
        <div className={styles.list}>
          {/* The words of this row are repeated inside each case for phones and screen readers. */}
          <div className={styles.columns} aria-hidden="true">
            <span>{copy.columnChange}</span>
            <span>{copy.columnWarnings}</span>
            <span>{copy.columnCountry}</span>
            <span>{copy.columnDate}</span>
            <span>{copy.columnRecruiter}</span>
          </div>
          <ul>
            {cases.map((c) => (
              <li key={c.id}>
                <Link href={`/cases/${c.id}`} className={styles.row}>
                  <div className={styles.change}>
                    <span className={styles.caseName}>
                      {copy.caseTitle(c.id)}{" "}
                      <span className={styles.status} data-status={c.status}>
                        {copy.status[c.status]}
                      </span>
                    </span>
                    <ChangeLine view={c} size="row" />
                    {c.changedCount > 1 && <span className={styles.more}>{copy.changes(c.changedCount)}</span>}
                  </div>
                  <span className={styles.warnings} data-none={c.warningCount === 0 || undefined}>
                    <b>{c.warningCount}</b> <span className={styles.label}>{copy.warningsWord(c.warningCount)}</span>
                  </span>
                  <span className={styles.cell}>{c.country ? copy.countries[c.country] : copy.countryUnknown}</span>
                  <span className={styles.cell}>{showDate(lang, c.date)}</span>
                  <span className={styles.cell}>
                    {c.matches.length > 0 && <span className={styles.match}>{copy.possibleMatch}</span>}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      {cases.some((c) => c.matches.length > 0) && <p className={styles.matchNote}>{copy.matchNote}</p>}
    </Screen>
  );
}
