"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { LANGUAGE_NAMES, type Lang } from "@/copy";
import { AccountLink } from "./account-link";
import { CloseIcon, MenuIcon } from "./icons";
import { useLanguage } from "./language";
import { Mark } from "./mark";

/** The links in the bar. On a phone they are behind the menu button. */
const LINKS = [
  { href: "/check", label: "check" },
  { href: "/message", label: "message" },
  { href: "/cases", label: "cases" },
] as const;

export function Header() {
  const { lang, t, setLang } = useLanguage();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const other: Lang = lang === "en" ? "hi" : "en";

  useEffect(() => setOpen(false), [path]);

  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);

  return (
    <header className="header ground-cobalt">
      <div className="header-inner">
        <Link href="/" className="brand">
          <Mark className="brand-mark" />
          {t.appName}
        </Link>
        <button
          type="button"
          className="menu-button"
          aria-expanded={open}
          aria-controls="menu"
          aria-label={open ? t.nav.closeMenu : t.nav.openMenu}
          onClick={() => setOpen(!open)}
        >
          {open ? <CloseIcon /> : <MenuIcon />}
        </button>
        <nav id="menu" className="nav" data-closed={!open || undefined} aria-label={t.nav.label}>
          {LINKS.map(({ href, label }) => (
            <Link
              key={href}
              href={href}
              className="nav-link"
              aria-current={path === href || path.startsWith(`${href}/`) ? "page" : undefined}
              onClick={() => setOpen(false)}
            >
              {t.nav[label]}
            </Link>
          ))}
          <AccountLink />
        </nav>
        <button type="button" className="nav-link" lang={other} onClick={() => setLang(other)}>
          {LANGUAGE_NAMES[other]}
        </button>
      </div>
    </header>
  );
}
