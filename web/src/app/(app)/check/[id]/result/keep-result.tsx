"use client";

import { useEffect, useState } from "react";
import { CheckIcon, CopyIcon, PrintIcon, ShareIcon } from "@/components/icons";
import { useLanguage } from "@/components/language";
import type { CheckResult } from "@/lib/api/types";
import styles from "./result.module.css";
import { SaveResult } from "./save-result";
import { summaryText } from "./summary-text";

/** The summary to share, copy or print, and the offer to save. */
export function KeepResult({ result, path }: { result: CheckResult; path: string }) {
  const { t } = useLanguage();
  const text = summaryText(t, result);
  const [canShare, setCanShare] = useState(false);
  const [copied, setCopied] = useState<"no" | "yes" | "failed">("no");

  useEffect(() => setCanShare(typeof navigator.share === "function"), []);
  useEffect(() => {
    if (copied !== "yes") return;
    const timer = setTimeout(() => setCopied("no"), 2500);
    return () => clearTimeout(timer);
  }, [copied]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied("yes");
    } catch {
      setCopied("failed");
    }
  }

  return (
    <section className={styles.keep}>
      <div className="stack">
        <h2>{t.keep.title}</h2>
        <p>{t.keep.lost}</p>
        <div className={styles.ways}>
          {canShare && (
            // Closing the share sheet without choosing is not an error.
            <button type="button" className="button" onClick={() => navigator.share({ text }).catch(() => {})}>
              <ShareIcon />
              {t.keep.share}
            </button>
          )}
          <button type="button" className="button" onClick={copy}>
            {copied === "yes" ? <CheckIcon /> : <CopyIcon />}
            <span aria-live="polite">{copied === "yes" ? t.keep.copied : t.keep.copy}</span>
          </button>
          <button type="button" className="button" onClick={() => window.print()}>
            <PrintIcon />
            {t.keep.print}
          </button>
        </div>
        {copied === "failed" && (
          <p className="error" role="alert">
            {t.keep.copyFailed}
          </p>
        )}
        <SaveResult result={result} path={path} />
      </div>
      {/* It scrolls inside, so it can be reached with the keyboard. Only this is printed (result.module.css). */}
      <div className={styles.summary} tabIndex={0} role="region" aria-label={t.keep.summaryLabel} data-print>
        {text}
      </div>
    </section>
  );
}
