"use client";

import Link from "next/link";
import { loginHref } from "@/components/account-link";
import { LockIcon } from "./icons";
import { Screen } from "@/components/screen";
import { useLanguage } from "@/components/language";
import type { Request } from "./use-request";
import styles from "./cases.module.css";

/** Everything a cases screen can be before it has its data: loading, not logged in, or failed. */
export function Waiting({
  request,
  retry,
  path,
}: {
  request: Exclude<Request<unknown>, { state: "ready" }>;
  retry: () => void;
  path: string;
}) {
  const { t } = useLanguage();

  if (request.state === "loading") {
    return (
      <Screen ground="cobalt">
        <p role="status" className="visually-hidden">
          {t.loading}
        </p>
        <div className={styles.folders} aria-hidden="true">
          {[0, 1, 2].map((i) => (
            <div key={i} className={`${styles.folder} ${styles.ghost}`} />
          ))}
        </div>
      </Screen>
    );
  }
  if (request.state === "signedOut") {
    return (
      <Screen ground="cobalt" className={styles.middle}>
        <div className={styles.empty}>
        <div className={styles.message}>
          <h1>{t.cases.logInTitle}</h1>
          <p className="lead">{t.cases.logInText}</p>
          <div className={styles.actions}>
            <Link href={loginHref(path)} className="button primary">
              {t.nav.login}
            </Link>
            <Link href="/check" className="text-button">
              {t.login.skip}
            </Link>
          </div>
        </div>
        {/* A folder that is locked. */}
        <div className={styles.emptyPicture} data-locked aria-hidden="true">
          <div className={`${styles.folder} ${styles.emptyFolder}`}>
            <LockIcon />
          </div>
        </div>
        </div>
      </Screen>
    );
  }
  return (
    <Screen ground="cobalt" className={styles.middle}>
      <div className={styles.message}>
        <h1>{t.cases.errorTitle}</h1>
        <p className="lead" role="alert">{request.offline ? t.cases.errorOffline : t.cases.errorOther}</p>
        <div className={styles.actions}>
          <button type="button" className="button primary" onClick={retry}>
            {t.cases.tryAgain}
          </button>
        </div>
      </div>
    </Screen>
  );
}
