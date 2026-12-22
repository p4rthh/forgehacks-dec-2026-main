"use client";

import Link from "next/link";
import { useState } from "react";
import { Comparison } from "@/components/comparison";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { Screen } from "@/components/screen";
import { ChangeLine } from "./change-line";
import { DeleteCase } from "./delete-case";
import type { CaseView } from "./model";
import { Sharing } from "./sharing";
import { asResult } from "./as-result";
import { showDate } from "./words";
import styles from "./case.module.css";

/** A worker's own saved check: the result, who can see it, and delete. */
export function WorkerCase({ view }: { view: CaseView }) {
  const { lang, t } = useLanguage();
  const copy = t.cases;
  const [shared, setShared] = useState(view.shared);

  return (
    <>
      <Screen ground="cobalt" className={styles.top}>
        <Link href="/cases" className={styles.back}>
          {copy.backMine}
        </Link>
        <ChangeLine view={view} size="page" as="h1" />
        <p className={styles.meta}>
          {copy.savedOn(showDate(lang, view.date))}
          {view.country && <> · {copy.countries[view.country]}</>}
          {view.changedCount > 0 && <> · {copy.changes(view.changedCount)}</>}
          {view.warningCount > 0 && <> · {copy.warnings(view.warningCount)}</>}
        </p>
        {view.invented && <InventedBanner />}
      </Screen>
      <Screen>
        <div className={styles.worker}>
          <aside className={styles.side}>
            <Sharing view={view} shared={shared} onChange={setShared} />
          </aside>
          <section className={styles.result} aria-labelledby="all-terms">
            <h2 id="all-terms">{copy.allTerms}</h2>
            <p className="muted">{copy.savedNote}</p>
            <Comparison result={asResult(view)} stored />
            <DeleteCase id={view.savedId!} shared={shared} />
          </section>
        </div>
      </Screen>
    </>
  );
}
