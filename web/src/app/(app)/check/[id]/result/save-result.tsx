"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { loginHref } from "@/components/account-link";
import { useLanguage } from "@/components/language";
import type { CheckResult } from "@/lib/api/types";
import { likelyCountry } from "@/lib/countries";
import { CASE_COUNTRIES, momen, MomenError, type CaseCountry } from "@/lib/momen";
import styles from "./result.module.css";

/** Results saved from this tab, by account, so that coming back does not offer to save them twice. */
const saved = new Map<string, number>();

const isCaseCountry = (value: string | null): value is CaseCountry =>
  (CASE_COUNTRIES as readonly (string | null)[]).includes(value);

/** Saving to an account: offered, never needed. Nothing when no account service is connected. */
export function SaveResult({ result, path }: { result: CheckResult; path: string }) {
  const { t } = useLanguage();
  const likely = likelyCountry(result.facts);
  const [signedIn, setSignedIn] = useState(false);
  const [country, setCountry] = useState<CaseCountry | "">(isCaseCountry(likely) ? likely : "");
  const [saving, setSaving] = useState(false);
  const [caseId, setCaseId] = useState<number | null>(null);
  const [problem, setProblem] = useState<"saveFailed" | "saveUnreachable" | "signInAgain" | "chooseCountry" | null>(null);

  const savedKey = () => `${momen?.session()?.accountId} ${path}`;

  useEffect(() => {
    if (!momen?.session()) return;
    setSignedIn(true);
    setCaseId(saved.get(savedKey()) ?? null);
  }, []);

  if (!momen) return null;

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!momen) return;
    if (!country) return setProblem("chooseCountry");
    setProblem(null);
    setSaving(true);
    // Whoever pressed Save, even if someone else is logged in by the time the answer comes.
    const key = savedKey();
    try {
      const id = await momen.saveCase(result, country);
      saved.set(key, id);
      setCaseId(id);
    } catch (error) {
      const signedOut = error instanceof MomenError && error.problem === "signed_out";
      if (signedOut) setSignedIn(false);
      setProblem(
        signedOut
          ? "signInAgain"
          : error instanceof MomenError && error.problem === "unreachable"
            ? "saveUnreachable"
            : "saveFailed",
      );
    } finally {
      setSaving(false);
    }
  }

  if (caseId !== null) {
    return (
      <div className={styles.save}>
        <p role="status">{t.keep.saved}</p>
        <Link className="button" href={`/cases/${caseId}`}>
          {t.keep.openSaved}
        </Link>
      </div>
    );
  }

  return (
    <form className={styles.save} onSubmit={save} noValidate>
      <p>{t.keep.saveHelp}</p>
      {problem && (
        <p className="error" role="alert">
          {t.keep[problem]}
        </p>
      )}
      {signedIn ? (
        <>
          <label className="field">
            {t.keep.country}
            <select
              className="input"
              value={country}
              onChange={(event) => setCountry(event.target.value as CaseCountry | "")}
            >
              <option value="" disabled>
                {t.keep.chooseCountry}
              </option>
              {CASE_COUNTRIES.map((code) => (
                <option key={code} value={code}>
                  {t.countries[code]}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className="button primary" disabled={saving}>
            {saving ? t.keep.saving : t.keep.save}
          </button>
        </>
      ) : (
        // The result stays in memory while the person logs in, and `next` brings them back to it.
        <Link className="button primary" href={loginHref(path)}>
          {t.keep.save}
        </Link>
      )}
    </form>
  );
}
