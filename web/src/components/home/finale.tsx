"use client";

import Link from "next/link";
import { useLanguage } from "@/components/language";
import { Mark } from "@/components/mark";
import styles from "./finale.module.css";
import beside from "./fox-beside.webp";
import below from "./fox-below.webp";

/** One line and one button, with a smaller way to the message check above it. The fox comes looking for the button and points at it. */
export function Finale() {
  const { t } = useLanguage();
  const { finale, gotMessage, tryNow } = t.home;
  return (
    <section className={styles.section} aria-labelledby="finale-title">
      <h2 id="finale-title" className={styles.title}>
        {finale}
      </h2>
      <div className={styles.call}>
        <p className={styles.message}>
          {gotMessage.ask} <Link href="/message">{gotMessage.link}</Link>
        </p>
        <Link href="/check" className={styles.button} data-goal>
          {tryNow}
        </Link>
      </div>
      <div className={styles.spot} data-fox="end" aria-hidden="true">
        {/* Only where nothing can move: the same fox, already pointing. Not loaded otherwise. */}
        <picture className={styles.still}>
          <source media="(max-width: 40rem)" srcSet={below.src} width={below.width} height={below.height} />
          <img src={beside.src} width={beside.width} height={beside.height} alt="" loading="lazy" />
        </picture>
      </div>
    </section>
  );
}

export function HomeFooter() {
  const { t } = useLanguage();
  const { footer, login } = t.home;
  return (
    <footer className={styles.footer}>
      <span className={styles.brand}>
        <Mark className={styles.mark} />
        {t.appName}
      </span>
      <nav className={styles.links} aria-label={footer.label}>
        <Link href="/message">{footer.message}</Link>
        <Link href="/check">{footer.check}</Link>
        <Link href="/login">{login}</Link>
      </nav>
      <p className={styles.advice}>{t.notAdvice}</p>
    </footer>
  );
}
