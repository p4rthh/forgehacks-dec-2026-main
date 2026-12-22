"use client";

import type { CSSProperties } from "react";
import type { Passage } from "./find-lines";
import styles from "./message.module.css";
import { SignNote } from "./sign-note";

const ARABIC = /\p{Script=Arabic}/u;

/** The message as a sheet of paper: found lines marked, each sign beside its line (under it on a phone). */
export function Letter({ title, passages, firstMark = 0 }: { title: string; passages: Passage[]; firstMark?: number }) {
  let mark = firstMark;
  return (
    <section className={styles.letter} aria-label={title}>
      <div className={styles.row}>
        <h2 className={styles.letterTitle}>{title}</h2>
      </div>
      {passages.map(({ text, signs }, index) => {
        const lang = ARABIC.test(text) ? "ar" : undefined;
        if (!signs.length) {
          return (
            <div key={index} className={styles.row}>
              <p className={styles.words} dir="auto" lang={lang}>
                {text}
              </p>
            </div>
          );
        }
        return (
          <div key={index} className={styles.row} data-found style={{ "--mark": Math.min(mark++, 5) } as CSSProperties}>
            <p className={styles.words} dir="auto" lang={lang}>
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
