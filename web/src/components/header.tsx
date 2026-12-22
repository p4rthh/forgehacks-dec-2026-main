"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LANGUAGE_NAMES, type Lang } from "@/copy";
import { useLanguage } from "./language";
import { Mark } from "./mark";

export function Header() {
  const { lang, t, setLang } = useLanguage();
  const onCases = usePathname().startsWith("/cases");

  return (
    <header className="header">
      <div className="header-inner">
        <Link href="/" className="brand">
          <Mark className="brand-mark" />
          {t.appName}
        </Link>
        <div className="lang-switch" role="group" aria-label={t.languageLabel}>
          {(Object.keys(LANGUAGE_NAMES) as Lang[]).map((code) => (
            <button key={code} type="button" lang={code} aria-pressed={lang === code} onClick={() => setLang(code)}>
              {LANGUAGE_NAMES[code]}
            </button>
          ))}
        </div>
        <nav className="nav">
          <Link href="/check" aria-current={onCases ? undefined : "page"}>
            {t.nav.check}
          </Link>
          <Link href="/cases" aria-current={onCases ? "page" : undefined}>
            {t.nav.cases}
          </Link>
        </nav>
      </div>
    </header>
  );
}
