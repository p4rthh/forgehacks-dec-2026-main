"use client";

import Link from "next/link";
import { useState } from "react";
import { Comparison } from "@/components/comparison";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { Screen } from "@/components/screen";
import { useBrief } from "@/lib/brief/use-brief";
import { HANDLING_STATUSES, momen, MomenError, type HandlingStatus } from "@/lib/momen";
import { BriefEditor } from "./brief-editor";
import { ChangeLine } from "./change-line";
import type { SharedView } from "./model";
import { showDate } from "./words";
import styles from "./case.module.css";

/** A shared case for support group staff: what changed on the left, the brief to edit on the right. */
export function SupportCase({ view, related }: { view: SharedView; related: SharedView[] }) {
  const { lang, t } = useLanguage();
  const copy = t.cases;

  return (
    <>
      <Screen ground="night" className={styles.top}>
        <Link href="/cases" className={styles.back}>
          {copy.backShared}
        </Link>
        <p className={styles.meta}>
          {copy.caseTitle(view.id)} · {copy.savedOn(showDate(lang, view.date))}
          {view.country && <> · {t.countries[view.country]}</>}
        </p>
        <ChangeLine view={view} size="page" as="h1" />
        {view.invented && <InventedBanner />}
        <div className={styles.facts}>
          <CaseStatus view={view} />
          <Recruiter view={view} />
        </div>
        <a href="#brief" className={`button ${styles.jump}`}>
          {copy.brief.jump}
        </a>
      </Screen>
      <Screen>
        <div className={styles.support}>
          <section className={styles.result} aria-labelledby="all-terms">
            <h2 id="all-terms">{copy.allTerms}</h2>
            <p className="muted">{copy.savedNoteStaff}</p>
            <Comparison result={view} stored />
          </section>
          <section id="brief" className={styles.brief} aria-labelledby="brief-title">
            <h2 id="brief-title">{copy.brief.title}</h2>
            <CaseBrief view={view} related={related} />
          </section>
        </div>
      </Screen>
    </>
  );
}

/** The draft, or why there is none yet. A failed request never looks like an empty, finished brief. */
function CaseBrief({ view, related }: { view: SharedView; related: SharedView[] }) {
  const { t } = useLanguage();
  const { request, retry } = useBrief(view, related);

  if (request.state === "loading") return <p role="status">{t.loading}</p>;
  if (request.state === "failed") {
    return (
      <div className={`card ${styles.noBrief}`}>
        <p className="error" role="alert">
          {request.offline ? t.cases.errorOffline : t.cases.errorOther}
        </p>
        <button type="button" className="button primary" onClick={retry}>
          {t.cases.tryAgain}
        </button>
      </div>
    );
  }
  return <BriefEditor brief={request.brief} />;
}

/** Where the support group is with this case. The built-in invented cases cannot be changed. */
function CaseStatus({ view }: { view: SharedView }) {
  const { t } = useLanguage();
  const copy = t.cases;
  const [status, setStatus] = useState(view.status);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<"gone" | "failed" | "signedOut" | null>(null);

  async function choose(next: HandlingStatus) {
    if (busy || next === status) return;
    const before = status;
    setStatus(next);
    setProblem(null);
    setBusy(true);
    try {
      if (!(await momen!.setStatus(view.savedId!, next))) {
        setStatus(before);
        setProblem("gone");
      }
    } catch (error) {
      setStatus(before);
      setProblem(error instanceof MomenError && error.problem === "signed_out" ? "signedOut" : "failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <h2 className={styles.small}>{copy.statusTitle}</h2>
      {view.savedId === null ? (
        <p>{copy.status[status]}</p>
      ) : (
        <div className={styles.segments} role="group" aria-label={copy.statusTitle}>
          {HANDLING_STATUSES.map((s) => (
            <button key={s} type="button" aria-pressed={s === status} aria-disabled={busy} onClick={() => choose(s)}>
              {copy.status[s]}
            </button>
          ))}
        </div>
      )}
      <div role="alert">{problem && <p className="error">{{ gone: copy.statusGone, failed: copy.statusFailed, signedOut: copy.sharing.problems.signedOut }[problem]}</p>}</div>
    </div>
  );
}

/** Private to the support group. */
function Recruiter({ view }: { view: SharedView }) {
  const { lang, t } = useLanguage();
  const copy = t.cases;
  const { name, licence } = view.recruiter;

  return (
    <div>
      <h2 className={styles.small}>{copy.recruiterTitle}</h2>
      {name || licence ? (
        <p>
          <strong>{name || copy.recruiterNoName}</strong>
          {licence && <> · {copy.licence(licence)}</>}
        </p>
      ) : (
        <p>{copy.recruiterNone}</p>
      )}
      {view.matches.length > 0 && (
        <>
          <p className={styles.matches}>
            <strong>{copy.possibleMatch}:</strong>{" "}
            {view.matches.map((m, i) => (
              <span key={m.id}>
                {i > 0 && ", "}
                <Link href={`/cases/${m.id}`}>{copy.caseTitle(m.id)}</Link> ({showDate(lang, m.date)})
              </span>
            ))}
          </p>
          <p className="muted">{copy.matchNote}</p>
        </>
      )}
      {(name || licence) && <p className="muted">{copy.recruiterPrivate}</p>}
    </div>
  );
}
