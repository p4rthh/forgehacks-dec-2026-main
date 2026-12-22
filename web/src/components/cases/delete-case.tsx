"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useLanguage } from "@/components/language";
import { momen } from "@/lib/momen";
import styles from "./case.module.css";

/** Asks once more in the same place, then deletes for good. */
export function DeleteCase({ id, shared }: { id: number; shared: boolean }) {
  const { t } = useLanguage();
  const copy = t.cases.remove;
  const router = useRouter();
  const [step, setStep] = useState<"closed" | "asking" | "busy">("closed");
  const [failed, setFailed] = useState(false);
  const keep = useRef<HTMLButtonElement>(null);
  const open = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  const sending = useRef(false);
  const here = useRef(true);

  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
    };
  }, []);

  // The focus follows the question, and goes back when it is answered with "keep".
  useEffect(() => {
    if (step === "asking" && !wasOpen.current) keep.current?.focus();
    if (step === "closed" && wasOpen.current) open.current?.focus();
    wasOpen.current = step !== "closed";
  }, [step]);

  async function remove() {
    if (sending.current) return;
    sending.current = true;
    setStep("busy");
    setFailed(false);
    try {
      // False means it was already gone, which is what was asked for.
      await momen!.deleteCase(id);
      // The address no longer leads anywhere, so Back should not return to it.
      if (here.current) router.replace("/cases");
    } catch {
      sending.current = false;
      setFailed(true);
      setStep("asking");
    }
  }

  if (step === "closed") {
    return (
      <button ref={open} type="button" className={`button ${styles.delete}`} onClick={() => setStep("asking")}>
        {copy.button}
      </button>
    );
  }
  return (
    <div className={`card ${styles.confirm}`} role="group" aria-labelledby="delete-question">
      <h3 id="delete-question">{copy.question}</h3>
      <p>{shared ? copy.meansShared : copy.means}</p>
      <div className={styles.choices}>
        <button ref={keep} type="button" className="button" disabled={step === "busy"} onClick={() => {
          setFailed(false);
          setStep("closed");
        }}>
          {copy.keep}
        </button>
        <button type="button" className="button primary" aria-disabled={step === "busy"} onClick={remove}>
          {step === "busy" ? copy.busy : copy.confirm}
        </button>
      </div>
      <div role="alert">{failed && <p className="error">{copy.failed}</p>}</div>
    </div>
  );
}
