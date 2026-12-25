"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { FlatFox } from "@/components/flat-fox";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { Screen } from "@/components/screen";
import { api, ServiceError } from "@/lib/api/client";
import type { CheckProgress } from "@/lib/api/types";
import { keepDraft } from "@/lib/check-draft";
import styles from "./checking.module.css";

const POLL_MS = 300;
/** Long enough to read that it is done. */
const DONE_MS = 500;

export default function CheckingPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [progress, setProgress] = useState<CheckProgress | null>(null);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let cancelled = false;

    async function poll() {
      try {
        const next = await api.getProgress(id);
        if (cancelled) return;
        setProgress(next);
        const done = next.reading_a === "done" && next.reading_b === "done";
        // Replaced, not added: Back goes to the papers, not to this wait.
        timer = done ? setTimeout(() => router.replace(`/check/${id}/result`), DONE_MS) : setTimeout(poll, POLL_MS);
      } catch (error) {
        if (cancelled) return;
        if (!(error instanceof ServiceError)) return setGone(true);
        // Back to the papers, all still chosen, with the reason.
        keepDraft({ problem: error });
        router.replace("/check");
      }
    }

    poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [id, router]);

  if (gone) {
    return (
      <Screen narrow>
        <div className="stack">
          <h1 className="visually-hidden">{t.progress.newCheck}</h1>
          <p className="error" role="alert">{t.progress.gone}</p>
          <Link className="button primary" href="/check">
            {t.progress.newCheck}
          </Link>
        </div>
      </Screen>
    );
  }

  const sending = progress?.sent !== undefined;
  const done = progress?.reading_a === "done" && progress.reading_b === "done";
  // Rounded down, so 100% is only said when everything has left.
  const percent = Math.floor((progress?.sent ?? 0) * 100);

  return (
    <Screen ground="night" className={styles.page}>
      <div className={styles.scene}>
        <div>
          {progress?.invented && (
            <div className={styles.invented}>
              <InventedBanner />
            </div>
          )}
          <h1 className={styles.title}>{sending ? t.progress.sendingTitle : t.progress.title}</h1>
          <div className={styles.now}>
            <p className="lead" role="status">
              {done ? t.progress.done : sending ? t.progress.sendingHelp : t.progress.reading}
            </p>
            {sending && (
              <>
                <p className={styles.time}>{t.progress.sending(percent)}</p>
                <div
                  className={styles.sent}
                  role="progressbar"
                  aria-label={t.progress.sendingTitle}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={percent}
                >
                  <span style={{ transform: `scaleX(${percent / 100})` }} />
                </div>
              </>
            )}
          </div>
          {!sending && !done && progress && !progress.invented && (
            <p className={styles.time}>
              {t.progress.time} <Clock />
            </p>
          )}
        </div>
        <FlatFox className={styles.fox} />
      </div>
    </Screen>
  );
}

/** Minutes and seconds since the reading began. */
function Clock() {
  const { t } = useLanguage();
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    const start = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);

  const clock = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  // Not read out every second.
  return (
    <span className={styles.clock} aria-hidden="true">
      {t.progress.elapsed(clock)}
    </span>
  );
}
