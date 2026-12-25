"use client";

import { useEffect, useRef } from "react";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { Screen } from "@/components/screen";
import type { ServiceProblem } from "@/lib/api/types";
import type { MessageCheckError } from "@/lib/message-check";
import type { Message } from "./message-flow";
import styles from "./message.module.css";
import { Picture } from "./picture";
import { StepTitle } from "./step-title";
import { isExample } from "./write-step";

/** Step 2: what would be sent, to whom, and two answers. While the check runs, the same paper is read. */
export function ConsentStep({
  message,
  checking,
  problem,
  onChoose,
  onStop,
  onChange,
}: {
  message: Message;
  checking: "asking" | "local" | null;
  problem: MessageCheckError | null;
  onChoose: (consent: boolean) => void;
  onStop: () => void;
  onChange: () => void;
}) {
  const { t } = useLanguage();
  const words = t.message.consent;

  return (
    <Screen ground="cobalt" className={styles.page}>
      <div className={styles.choose} data-checking={checking !== null || undefined}>
        <div className={styles.kept}>
          <section className={`card ${styles.paper}`} aria-label={t.message.sheet}>
            {message.picture ? (
              <Picture file={message.picture} />
            ) : (
              <p className={styles.preview} dir="auto">
                {message.text.trim()}
              </p>
            )}
            {checking && <span className={styles.light} aria-hidden="true" />}
          </section>
          {isExample(message) && <InventedBanner />}
          {!checking && (
            <button type="button" className="text-button" onClick={onChange}>
              {t.message.change}
            </button>
          )}
        </div>

        {checking ? (
          <div className={styles.answer}>
            <StepTitle key="checking">{t.message.checking}</StepTitle>
            {checking === "asking" && <p className="lead">{t.message.checkingTime}</p>}
            <button type="button" className={`button ${styles.main}`} onClick={onStop}>
              {t.message.stop}
            </button>
          </div>
        ) : (
          <div className={styles.answer}>
            <StepTitle key="consent" focus={!problem} long>
              {words.title}
            </StepTitle>
            {problem && <Problem problem={problem} />}
            <p className={styles.agreement}>{words.intro}</p>
            <ul className={styles.services}>
              <li>
                <strong>Adaption</strong> {words.adaption}
              </li>
              <li>
                <strong>Kariaa</strong> {words.kariaa}
              </li>
            </ul>
            <p>{words.removed}</p>
            <p className={styles.agreement}>{words.remains}</p>
            <div className={styles.answers}>
              <button type="button" className={`button primary ${styles.main}`} onClick={() => onChoose(true)}>
                {words.agree}
              </button>
              <button
                type="button"
                className={`button ${styles.main}`}
                aria-describedby="rules-note"
                onClick={() => onChoose(false)}
              >
                {words.refuse}
              </button>
            </div>
            <p id="rules-note" className={styles.small}>
              {words.refuseNote}
            </p>
          </div>
        )}
      </div>
    </Screen>
  );
}

/** Why there is no result, with the code for whoever runs the service. */
function Problem({ problem }: { problem: MessageCheckError }) {
  const { t } = useLanguage();
  const alert = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    alert.current?.focus({ preventScroll: true });
    alert.current?.scrollIntoView({ block: "center" });
  }, [problem]);

  const { code, status } = problem;
  const known = code === "bad_reply" ? "badReply" : code;
  const own = Object.hasOwn(t.message.problems, code) && t.message.problems[code];
  const shared = Object.hasOwn(t.problems, known) && t.problems[known as ServiceProblem];
  return (
    <p ref={alert} tabIndex={-1} className="error" role="alert">
      {own || (typeof shared === "string" ? shared : t.problems.unknown)}
      {status !== null && (
        <>
          <br />
          <small>{t.problems.details(status, code)}</small>
        </>
      )}
    </p>
  );
}
