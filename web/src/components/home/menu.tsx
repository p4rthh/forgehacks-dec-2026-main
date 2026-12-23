"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useLanguage } from "@/components/language";
import styles from "./menu.module.css";

/** The links of the bar, behind one button on narrow screens. Same look as the menu of the app screens. */
export function Menu() {
  const { t } = useLanguage();
  const copy = t.home;
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!open) return;
    const listen = new AbortController(), { signal } = listen;
    const close = () => setOpen(false);
    window.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      close();
      button.current?.focus();
    }, { signal });
    window.addEventListener("pointerdown", (event) => {
      if (event.target instanceof Node && !panel.current?.contains(event.target) && !button.current?.contains(event.target)) close();
    }, { signal });
    // On to the page behind it, or a window that is wide enough for the bar itself.
    window.addEventListener("focusin", (event) => {
      if (event.target instanceof Node && !panel.current?.contains(event.target) && !button.current?.contains(event.target)) close();
    }, { signal });
    window.matchMedia("(max-width: 64rem)").addEventListener("change", close, { signal });
    // The bar leaves with the first screen.
    window.addEventListener("scroll", close, { signal, passive: true });
    return () => listen.abort();
  }, [open]);

  return (
    <>
      <button
        ref={button}
        type="button"
        className={styles.button}
        aria-expanded={open}
        aria-controls="home-menu"
        aria-label={open ? copy.closeMenu : copy.openMenu}
        onClick={() => setOpen(!open)}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" aria-hidden="true">
          <path d={open ? "M6 6l12 12M18 6L6 18" : "M4 8h16M4 16h16"} />
        </svg>
      </button>
      <nav ref={panel} id="home-menu" className={styles.menu} data-closed={!open || undefined} aria-label={copy.navLabel} onClick={(event) => event.target instanceof HTMLAnchorElement && setOpen(false)}>
        <a href="#how-it-works">{copy.how}</a>
        <a href="#what-we-check">{copy.what}</a>
        <a href="#support-groups">{copy.groups}</a>
        <Link href="/login">{copy.login}</Link>
      </nav>
    </>
  );
}
