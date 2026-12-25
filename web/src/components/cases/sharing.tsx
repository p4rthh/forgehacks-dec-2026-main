"use client";

import { useRef, useState } from "react";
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
  const sending = useRef(false);
  const [refused, setRefused] = useState({ name: false, licence: false });
  const [name, setName] = useState("");
  const [licence, setLicence] = useState("");
  const [problem, setProblem] = useState<"number" | "failed" | "signedOut" | null>(null);

  async function change() {
    if (sending.current) return;
    const next = !shared;
    const typed = { name, licence };
    if (next) {
      // The client leaves out anything that looks like a phone or passport number. Say so instead of dropping it quietly.
      const kept = cleanRecruiter(typed);
      const wrong = { name: !!name.trim() && !kept.name, licence: !!licence.trim() && !kept.licence };
      setRefused(wrong);
      if (wrong.name || wrong.licence) return setProblem("number");
    }
    sending.current = true;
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
      sending.current = false;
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
            <input className="input" value={name} aria-invalid={refused.name || undefined} aria-describedby={refused.name ? "sharing-problem" : undefined} maxLength={120} autoComplete="off" onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="field">
            {copy.recruiterLicence}
            <input className="input" value={licence} aria-invalid={refused.licence || undefined} aria-describedby={refused.licence ? "sharing-problem" : undefined} maxLength={60} autoComplete="off" onChange={(e) => setLicence(e.target.value)} />
          </label>
        </details>
      )}

      <button type="button" role="switch" aria-checked={shared} aria-busy={busy} aria-disabled={busy} className={styles.switch} onClick={change}>
        <span>{copy.switch}</span>
        <span className={styles.track} aria-hidden="true">
          <span className={styles.knob} />
        </span>
      </button>
      <p className="muted">{shared ? copy.offMeans : copy.onMeans}</p>
      <div role="alert">{problem && <p id="sharing-problem" className="error">{copy.problems[problem]}</p>}</div>
    </section>
  );
}
