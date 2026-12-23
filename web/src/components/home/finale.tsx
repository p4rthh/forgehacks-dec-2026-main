"use client";

import Link from "next/link";
import { useLanguage } from "@/components/language";
import { Mark } from "@/components/mark";
import styles from "./finale.module.css";

/** One line and one button, with a smaller way to the message check above it. The fox stands beside them and tips its hat. */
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
        <Link href="/check" className={styles.button}>
          {tryNow}
        </Link>
      </div>
      <div className={styles.spot} data-fox="end" aria-hidden="true" />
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
