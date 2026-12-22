"use client";

import Link from "next/link";
import { useRef } from "react";
import { fontRoles } from "@/app/fonts";
import { useLanguage } from "@/components/language";
import { Mark } from "@/components/mark";
import type { Lang } from "@/copy";
import { FoxCanvas } from "./fox-canvas";
import styles from "./home.module.css";

export function Home() {
  const { lang, t, setLang } = useLanguage();
  const copy = t.home;
  const headline = useRef<HTMLHeadingElement>(null);
  const spot = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLElement>(null);
  const title = copy.headline;
  const other: Lang = lang === "en" ? "hi" : "en";

  return (
    <div className={`${styles.page} ${fontRoles}`}>
      <FoxCanvas spot={spot} text={headline} bar={bar} />

      <header ref={bar} className={styles.bar}>
        <Link href="/" className={styles.brand}>
          <Mark className={styles.mark} />
          {t.appName}
        </Link>
        <nav className={styles.sections} aria-label={copy.navLabel}>
          {/* These sections are built later; until then the links stay on this page. */}
          <a href="#how-it-works">{copy.how}</a>
          <a href="#what-we-check">{copy.what}</a>
          <a href="#support-groups">{copy.groups}</a>
        </nav>
        <div className={styles.actions}>
          <button type="button" className={styles.quiet} lang={other} onClick={() => setLang(other)}>
            {other === "hi" ? "हिन्दी" : "English"}
          </button>
          {/* No login page yet. */}
          <a href="#login" className={`${styles.quiet} ${styles.login}`}>
            {copy.login}
          </a>
          <Link href="/check" className={styles.strongSmall}>
            {copy.tryNow}
          </Link>
        </div>
      </header>

      <main className={styles.hero}>
        <div className={styles.text}>
          {/* Keyed so the scan never paints over words React is replacing. */}
          <h1 key={lang} ref={headline} className={styles.headline}>
            {title.split("\n").map((row, i, rows) => (
              <span key={i} className={styles.row} data-ask={i === rows.length - 1 || undefined}>
                {row.split(" ").map((word, j) => (
                  <span key={j}>
                    {(i > 0 || j > 0) && " "}
                    <span data-word className={styles.word}>
                      {word}
                    </span>
                  </span>
                ))}
              </span>
            ))}
          </h1>
          <p className={styles.line}>{copy.line}</p>
          <div className={styles.buttons}>
            <Link href="/check" className={styles.strong}>
              {copy.tryNow}
            </Link>
            <Link href="/check?example" className={styles.second}>
              {copy.tryExample}
            </Link>
          </div>
        </div>
        <div ref={spot} className={styles.spot} aria-hidden="true" />
      </main>
    </div>
  );
}
