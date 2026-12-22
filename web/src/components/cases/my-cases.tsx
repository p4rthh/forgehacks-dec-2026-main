"use client";

import Link from "next/link";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { Mark } from "@/components/mark";
import { Screen } from "@/components/screen";
import { ChangeLine } from "./change-line";
import { LockIcon, PeopleIcon } from "./icons";
import type { CaseView } from "./model";
import { showDate } from "./words";
import styles from "./cases.module.css";

/** A worker's saved checks, each a white folder led by its biggest change. */
export function MyCases({ cases }: { cases: CaseView[] }) {
  const { t } = useLanguage();

  if (cases.length === 0) {
    return (
      <Screen ground="cobalt" className={styles.middle}>
        <div className={styles.empty}>
          <div className={styles.message}>
            <h1>{t.cases.emptyTitle}</h1>
            <p className="lead">{t.cases.emptyText}</p>
            <div className={styles.actions}>
              <Link href="/check" className="button primary">
                {t.cases.newCheck}
              </Link>
            </div>
          </div>
          {/* An empty folder with the fox looking over it. */}
          <div className={styles.emptyPicture} aria-hidden="true">
            <Mark className={styles.emptyFox} />
            <div className={`${styles.folder} ${styles.emptyFolder}`} />
          </div>
        </div>
      </Screen>
    );
  }

  return (
    <Screen ground="cobalt">
      <div className={styles.head}>
        <h1>{t.cases.mineTitle}</h1>
        <Link href="/check" className="button">
          {t.cases.newCheck}
        </Link>
      </div>
      {cases.some((c) => c.invented) && <InventedBanner />}
      <ul className={styles.folders}>
        {cases.map((c, i) => (
          <li key={c.id} style={{ "--i": Math.min(i, 5) } as React.CSSProperties}>
            <Folder view={c} />
          </li>
        ))}
      </ul>
    </Screen>
  );
}

function Folder({ view }: { view: CaseView }) {
  const { lang, t } = useLanguage();
  return (
    <Link href={`/cases/${view.id}`} className={`${styles.folder} ground-paper`}>
      <span className={styles.tab}>{showDate(lang, view.date)}</span>
      <ChangeLine view={view} size="card" />
      <p className={styles.counts}>
        {[
          view.changedCount > 0 && t.cases.changes(view.changedCount),
          view.warningCount > 0 && t.cases.warnings(view.warningCount),
          view.country && t.cases.countries[view.country],
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <p className={styles.mark} data-shared={view.shared || undefined}>
        {view.shared ? <PeopleIcon /> : <LockIcon />}
        {view.shared ? t.cases.sharedMark : t.cases.privateMark}
      </p>
    </Link>
  );
}
