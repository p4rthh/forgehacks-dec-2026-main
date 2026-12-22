"use client";

import { useState } from "react";
import { useLanguage } from "@/components/language";
import { cleanRecruiter, momen, MomenError } from "@/lib/momen";
import type { CaseView } from "./model";
import { LockIcon, PeopleIcon } from "./icons";
import styles from "./case.module.css";

/** Who can see a case, and the switch that changes it. What is shared is written above the switch, before it is used. */
export function Sharing({ view, shared, onChange }: { view: CaseView; shared: boolean; onChange: (shared: boolean) => void }) {
  const { t } = useLanguage();
  const copy = t.cases.sharing;
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [licence, setLicence] = useState("");
  const [problem, setProblem] = useState<"number" | "failed" | "signedOut" | null>(null);

  async function change() {
    if (busy) return;
    const next = !shared;
    const typed = { name, licence };
    if (next) {
      // The client leaves out anything that looks like a phone or passport number. Say so instead of dropping it quietly.
      const kept = cleanRecruiter(typed);
      if ((name.trim() && !kept.name) || (licence.trim() && !kept.licence)) return setProblem("number");
    }
    setProblem(null);
    setBusy(true);
    try {
      await momen!.setSharing(view.savedId!, next ? { shared: true, recruiter: typed } : { shared: false });
      onChange(next);
      if (!next) {
        setName("");
        setLicence("");
      }
    } catch (error) {
      setProblem(error instanceof MomenError && error.problem === "signed_out" ? "signedOut" : "failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={`card ${styles.sharing}`} aria-labelledby="who-sees" data-shared={shared || undefined}>
      <h2 id="who-sees">{copy.title}</h2>
      <p className={styles.now} aria-live="polite">
        {shared ? <PeopleIcon /> : <LockIcon />}
        {shared ? copy.nowShared : copy.nowPrivate}
      </p>

      <h3>{shared ? copy.theySee : copy.theyWouldSee}</h3>
      <ul className={styles.bullets}>
        {copy.seen.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      <h3>{copy.neverSee}</h3>
      <ul className={styles.bullets} data-never>
        {copy.unseen.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>

      {!shared && (
        <details className={styles.recruiter}>
          <summary>{copy.addRecruiter}</summary>
          <p className="muted">{copy.addRecruiterNote}</p>
          <label className="field">
            {copy.recruiterName}
            <input className="input" value={name} maxLength={120} autoComplete="off" onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="field">
            {copy.recruiterLicence}
            <input className="input" value={licence} maxLength={60} autoComplete="off" onChange={(e) => setLicence(e.target.value)} />
          </label>
        </details>
      )}

      <button type="button" role="switch" aria-checked={shared} aria-busy={busy} className={styles.switch} onClick={change}>
        <span>{copy.switch}</span>
        <span className={styles.track} aria-hidden="true">
          <span className={styles.knob} />
        </span>
      </button>
      <p className="muted">{shared ? copy.offMeans : copy.onMeans}</p>
      <div role="alert">{problem && <p className="error">{copy.problems[problem]}</p>}</div>
    </section>
  );
}
