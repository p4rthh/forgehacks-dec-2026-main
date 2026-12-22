"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { CameraIcon } from "@/components/icons";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { Screen } from "@/components/screen";
import { serviceConnected } from "@/lib/api/client";
import { COPY } from "@/copy";
import sheetStyles from "../check/check.module.css";
import { FileSheet } from "../check/file-sheet";
import { Sheet } from "../check/sheet";
import type { Message } from "./message-flow";
import styles from "./message.module.css";
import { StepTitle } from "./step-title";

const PICTURES = ["image/png", "image/jpeg"];

/** Step 1: one large box for the message or a picture of it. */
export function WriteStep({
  message,
  onChange,
  onNext,
}: {
  message: Message;
  onChange: (message: Message) => void;
  onNext: () => void;
}) {
  const { t } = useLanguage();
  const [problem, setProblem] = useState<"empty" | "wrongFile" | "oneFile" | null>(null);
  const alert = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    if (problem) alert.current?.scrollIntoView({ block: "center" });
  }, [problem]);

  function change(next: Partial<Message>) {
    setProblem(null);
    onChange({ ...message, ...next });
  }

  function take(file: File, count: number) {
    if (count > 1) return setProblem("oneFile");
    if (file.type && !PICTURES.includes(file.type)) return setProblem("wrongFile");
    change({ picture: file });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!message.picture && !message.text.trim()) return setProblem("empty");
    onNext();
  }

  return (
    <Screen ground="cobalt" className={styles.page}>
      <form className={styles.write} onSubmit={submit} noValidate>
        <div className={styles.intro}>
          <StepTitle focus={false}>{t.message.title}</StepTitle>
          <p className="lead">{t.message.lead}</p>
        </div>

        <div className={styles.box}>
          <Sheet title={t.message.sheet} onFile={take}>
            {message.picture ? (
              <FileSheet file={message.picture} onRemove={() => change({ picture: null })} />
            ) : (
              <>
                <textarea
                  className={sheetStyles.writing}
                  dir="auto"
                  aria-label={t.message.textLabel}
                  placeholder={t.message.placeholder}
                  value={message.text}
                  onChange={(event) => change({ text: event.target.value })}
                />
                <div className={sheetStyles.pick}>
                  <label className={`button ${sheetStyles.pickButton}`}>
                    <CameraIcon />
                    {t.upload.addImage}
                    <input
                      type="file"
                      className="visually-hidden"
                      aria-label={t.message.imageLabel}
                      accept={PICTURES.join(",")}
                      onChange={(event) => event.target.files?.[0] && take(event.target.files[0], 1)}
                    />
                  </label>
                </div>
              </>
            )}
          </Sheet>
          {isExample(message) && <InventedBanner />}
          {problem && (
            <p ref={alert} className="error" role="alert">
              {t.message[problem]}
            </p>
          )}
        </div>

        <div className={styles.go}>
          <button type="submit" className={`button primary ${styles.main}`}>
            {t.message.next}
          </button>
          {!isExample(message) && (
            <button type="button" className="text-button" onClick={() => change({ text: t.message.example, picture: null })}>
              {t.message.tryExample}
            </button>
          )}
          <p className={styles.small}>
            {serviceConnected ? t.message.nothingSent : t.message.problems.service_not_connected}
          </p>
        </div>
      </form>
    </Screen>
  );
}

/** True until the invented message is changed. */
export function isExample(message: Message) {
  return message.picture === null && message.text === COPY.en.message.example;
}
