"use client";

import { useLanguage } from "./language";
import { Mark } from "./mark";

export function Footer() {
  const { t } = useLanguage();
  return (
    <footer className="footer ground-grey">
      <div className="footer-inner">
        <span className="brand">
          <Mark className="brand-mark" />
          {t.appName}
        </span>
        <p>{t.notAdvice}</p>
      </div>
    </footer>
  );
}
