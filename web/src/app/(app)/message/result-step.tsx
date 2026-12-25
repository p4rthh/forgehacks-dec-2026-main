"use client";

import Link from "next/link";
import { COPY } from "@/copy";
import { QuestionIcon } from "@/components/icons";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { Screen } from "@/components/screen";
import type { MessageCheckResult } from "@/lib/message-check";
import { byQuote, findLines } from "./find-lines";
import { Letter } from "./letter";
import type { Message } from "./message-flow";
import styles from "./message.module.css";
import { Picture } from "./picture";
import { SignNote } from "./sign-note";
import { StepTitle } from "./step-title";
import { isExample } from "./write-step";

/** Step 3: the message with what was found in it. Which words belong to which result: docs/message-check-copy.md. */
export function ResultStep({
  message,
  result,
  onAgain,
}: {
  message: Message;
  result: MessageCheckResult;
  onAgain: () => void;
}) {
  const { t } = useLanguage();
  const { state } = result;
  // A sign without a line has no words to show, whatever came with it.
  const warnings = result.warnings.map((warning) => ({
    ...warning,
    quote: warning.quote_source === "no_line" ? "" : warning.quote.trim(),
  }));

  const signs = warnings.filter((warning) => warning.kind === "warning_sign");
  const missing = warnings.filter((warning) => warning.kind === "missing_information");
  const withoutLine = signs.filter((sign) => !sign.quote);
  const translated = signs.filter((sign) => sign.quote && sign.quote_source === "english_translation");
  const original = signs.filter((sign) => sign.quote && sign.quote_source === "original_message");

  // The words of a picture are never typed here: only the lines with a sign come back.
  const { passages, elsewhere } = message.picture
    ? { passages: byQuote(original), elsewhere: [] }
    : findLines(message.text, original);
  const inTranslation = byQuote(translated);
  const marked = passages.filter((passage) => passage.signs.length).length;

  const own = passages.length > 0 && (
    <Letter key="own" title={message.picture ? t.message.fromPicture : t.message.sheet} passages={passages} />
  );
  const picture = message.picture && (
    <section key="picture" className={styles.letter} aria-label={t.message.picture}>
      <div className={styles.row}>
        <div className={styles.words}>
          <Picture file={message.picture} />
        </div>
      </div>
    </section>
  );
  const translation = inTranslation.length > 0 && (
    <Letter key="translation" title={t.message.fromTranslation} passages={inTranslation} firstMark={marked} />
  );
  const others = elsewhere.length > 0 && (
    <Letter key="others" title={t.message.otherLines} passages={byQuote(elsewhere)} firstMark={marked} />
  );

  const partial = partialNotes(result).map((note) => t.message[note]);
  // The service writes this notice in English; the two it can send are worded in copy.ts.
  const notice = (["noSigns", "noSignsInTranslation"] as const).find((key) => COPY.en.message[key] === result.no_signs_notice);

  return (
    <>
      <Screen ground="cobalt" className={styles.page}>
        <div className={styles.result} data-plain={!signs.length || undefined}>
          <div className={styles.summary}>
            <StepTitle long>{t.message.state[state]}</StepTitle>
            {!signs.length && (
              <p className={styles.agreement}>{notice ? t.message[notice] : result.no_signs_notice}</p>
            )}
            {partial.length > 0 && (
              <div className={`ground-grey ${styles.partial}`}>
                <QuestionIcon />
                <div>
                  {partial.map((note) => (
                    <p key={note}>{note}</p>
                  ))}
                </div>
              </div>
            )}
            {isExample(message) && <InventedBanner />}
            {!signs.length && missing.length > 0 && <Missing signs={missing} fromPicture={message.picture !== null} />}
          </div>

          <div className={styles.letters}>
            {marked ? [own, others, translation, picture] : [translation, others, own, picture]}
            {withoutLine.length > 0 && (
              <div className={styles.loose}>
                {withoutLine.map((sign, index) => (
                  <SignNote key={index} sign={sign} />
                ))}
              </div>
            )}
          </div>
          {signs.length > 0 && missing.length > 0 && <Missing signs={missing} fromPicture={message.picture !== null} />}
        </div>
      </Screen>

      <Screen>
        <div className={styles.end}>
          <p className={styles.privacy}>{result.privacy_notice === COPY.en.message.privacy ? t.message.privacy : result.privacy_notice}</p>
          <div className={styles.go}>
            <button type="button" className={`button primary ${styles.main}`} onClick={onAgain}>
              {t.message.again}
            </button>
            <Link href="/check" className={`button ${styles.main}`}>
              {t.message.compare}
            </Link>
          </div>
        </div>
      </Screen>
    </>
  );
}

/** What the message leaves out. Not a warning sign, so it stands apart and is not marked. */
function Missing({ signs, fromPicture }: { signs: MessageCheckResult["warnings"]; fromPicture: boolean }) {
  const { t } = useLanguage();
  return (
    <section className={styles.missing}>
      <h2>{t.message.missing}</h2>
      <div className={styles.loose}>
        {signs.map((sign, index) => (
          <SignNote
            key={index}
            sign={sign}
            part={sign.quote}
            partFrom={
              sign.quote_source === "english_translation"
                ? t.message.fromTranslation
                : fromPicture
                  ? t.message.fromPicture
                  : undefined
            }
          />
        ))}
      </div>
    </section>
  );
}

function partialNotes({ consent_given, model_status, kariaa_status }: MessageCheckResult) {
  const notes: ("modelFailed" | "kariaaNotSent" | "maybeSent" | "kariaaFailed")[] = [];
  if (consent_given && model_status === "could_not_check") notes.push("modelFailed");
  if (kariaa_status === "not_sent") notes.push("kariaaNotSent");
  if (kariaa_status === "not_sent" && consent_given) notes.push("maybeSent");
  if (kariaa_status === "could_not_check") notes.push("kariaaFailed");
  return notes;
}
