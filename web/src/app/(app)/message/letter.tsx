"use client";

import type { CSSProperties } from "react";
import type { Passage } from "./find-lines";
import styles from "./message.module.css";
import { SignNote } from "./sign-note";

/** Mostly letters that need the Arabic font. Not called Arabic for a screen reader: it can be Urdu. */
const isArabicScript = (text: string) => {
  const letters = text.match(/\p{L}/gu) ?? [];
  return letters.filter((letter) => /\p{Script=Arabic}/u.test(letter)).length > letters.length / 2;
};

/** The message as a sheet of paper: found lines marked, each sign beside its line (under it on a phone). */
export function Letter({ title, passages, firstMark = 0 }: { title: string; passages: Passage[]; firstMark?: number }) {
  let mark = firstMark;
  return (
    <section className={styles.letter} aria-label={title}>
      <div className={styles.row}>
        <h2 className={styles.letterTitle}>{title}</h2>
      </div>
      {passages.map(({ text, signs }, index) => {
        const arabic = isArabicScript(text) || undefined;
        if (!signs.length) {
          return (
            <div key={index} className={styles.row}>
              <p className={styles.words} dir="auto" data-arabic={arabic}>
                {text}
              </p>
            </div>
          );
        }
        return (
          <div key={index} className={styles.row} data-found style={{ "--mark": Math.min(mark++, 5) } as CSSProperties}>
            <p className={styles.words} dir="auto" data-arabic={arabic}>
              <mark>{text}</mark>
            </p>
            <div className={styles.notes}>
              {signs.map((sign, n) => (
                <SignNote key={n} sign={sign} part={isPart(sign.quote, text) ? sign.quote : undefined} />
              ))}
            </div>
          </div>
        );
      })}
    </section>
  );
}

/** Two signs can share a mark but not all of its lines: then each says which words are its own. */
function isPart(quote: string, marked: string) {
  const plain = (text: string) => text.replace(/\s+/g, " ").trim();
  return plain(quote) !== plain(marked);
}
