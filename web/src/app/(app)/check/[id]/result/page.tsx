"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect } from "react";
import { Comparison } from "@/components/comparison";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { NextSteps } from "@/components/next-steps";
import { Screen } from "@/components/screen";
import { useLoad } from "@/components/use-load";
import { WarningSigns } from "@/components/warning-signs";
import { api, serviceConnected } from "@/lib/api/client";
import { clearDraft } from "@/lib/check-draft";
import { BiggestChange } from "./biggest-change";
import { KeepResult } from "./keep-result";
import styles from "./result.module.css";
import { SimilarJobs } from "./similar-jobs";

/** Five bands, the most important first: the biggest change, every term, what to do, keeping it, similar jobs. */
export default function ResultPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const result = useLoad(id, () => api.getResult(id));

  // The waiting screen knows what to say about a check that failed or is no longer in this tab.
  const failed = result.state === "error";
  useEffect(() => {
    if (failed) router.replace(`/check/${id}`);
  }, [failed, id, router]);

  if (result.state !== "ready") {
    return (
      <Screen ground="cobalt">
        <p role="status">{t.loading}</p>
      </Screen>
    );
  }
  const { data } = result;
  return (
    <>
      <Screen ground="cobalt" className={styles.top}>
        {data.invented && <InventedBanner />}
        <h1 className={styles.title}>{t.result.title}</h1>
        <BiggestChange result={data} />
      </Screen>
      <Screen className={styles.band}>
        <div className={styles.parts}>
          <section>
            <h2>{t.result.everyTerm}</h2>
            <p className={styles.help}>{t.result.everyTermHelp}</p>
            <Comparison result={data} />
          </section>
          <WarningSigns warnings={data.warnings} />
        </div>
      </Screen>
      <Screen ground="night" className={styles.band}>
        <NextSteps />
      </Screen>
      <Screen className={styles.band}>
        <div className={styles.parts}>
          <KeepResult result={data} path={`/check/${id}/result`} />
          {serviceConnected && <SimilarJobs result={data} />}
          <Link className={`button ${styles.startOver}`} href="/check" onClick={clearDraft}>
            {t.result.startOver}
          </Link>
        </div>
      </Screen>
    </>
  );
}
