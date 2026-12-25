"use client";

import { pageOfSource } from "@/components/format";
import { useLanguage } from "@/components/language";
import type { ScamCheckCode, ScamCheckWarning } from "@/lib/message-check";
import styles from "./message.module.css";

/** One sign: what to check, who found it, and its published source if it has one. */
export function SignNote({
  sign,
  part,
  partFrom,
}: {
  sign: ScamCheckWarning;
  /** The words of this sign, when no marked line beside it shows exactly them. */
  part?: string;
  /** Where those words come from, if not from the message as typed. */
  partFrom?: string;
}) {
  const { t } = useLanguage();
  const known = Object.hasOwn(t.message.sign, sign.code);
  const page = sign.source ? pageOfSource(sign.source.url) : null;
  return (
    <div className={styles.note} data-code={sign.code}>
      <p className={styles.noteName}>{known ? t.message.sign[sign.code as ScamCheckCode] : t.message.otherSign}</p>
      {part && partFrom && <p className={styles.noteFrom}>{partFrom}</p>}
      {part && (
        <p className={styles.part} dir="auto">
          {part}
        </p>
      )}
      {sign.quote_source === "no_line" && <p>{t.message.noLine}</p>}
      <p className={styles.noteFrom}>
        {t.message.found[sign.origin]}
        {sign.source && (
          <>
            {" · "}
            {t.message.source}:{" "}
            <a href={sign.source.url} target="_blank" rel="noreferrer" lang="en">
              {sign.source.title}
            </a>
            {page !== null && <> · {t.warning.page(page).replace(" ", "\u00a0")}</>}
            <q lang="en" dir="ltr">
              {sign.source.quote}
            </q>
          </>
        )}
      </p>
    </div>
  );
}
