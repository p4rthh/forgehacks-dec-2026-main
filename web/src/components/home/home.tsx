"use client";

import Link from "next/link";
import { useCallback, useRef } from "react";
import { fontRoles } from "@/app/fonts";
import { useLanguage } from "@/components/language";
import { Mark } from "@/components/mark";
import type { Lang } from "@/copy";
import { Finale, HomeFooter } from "./finale";
import { FoxCanvas } from "./fox-canvas";
import { HowItWorks, HowStage } from "./how-it-works";
import styles from "./home.module.css";
import { Menu } from "./menu";
import { SupportGroups } from "./support-groups";
import { WhatWeCheck } from "./what-we-check";

export function Home() {
  const { lang, t, setLang } = useLanguage();
  const copy = t.home;
  const headline = useRef<HTMLHeadingElement>(null);
  const spot = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLElement>(null);
  const page = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLDivElement>(null);
  const screen = useRef<HTMLDivElement>(null);
  const next = useRef<HTMLElement>(null);
  const nextSpot = useRef<HTMLDivElement>(null);
  const nextScreen = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const rest = useRef<HTMLDivElement>(null);
  const story = useCallback(() => {
    if (!page.current || !track.current || !screen.current || !spot.current || !bar.current || !next.current || !nextSpot.current || !nextScreen.current || !stage.current || !rest.current) return null;
    return {
      within: page.current,
      track: track.current,
      hero: screen.current,
      heroSpot: spot.current,
      bar: bar.current,
      headline: () => headline.current,
      next: next.current,
      nextSpot: nextSpot.current,
      nextScreen: nextScreen.current,
      stage: stage.current,
      rest: rest.current,
    };
  }, []);
  const title = copy.headline;
  const other: Lang = lang === "en" ? "hi" : "en";

  return (
    <div ref={page} className={`${styles.page} ${fontRoles}`}>
      <FoxCanvas spot={spot} text={headline} bar={bar} story={story} />

      {/* Leaves together with the first screen. */}
      <div className={styles.barTrack}>
        <header ref={bar} className={styles.bar}>
          <Link href="/" className={styles.brand}>
            <Mark className={styles.mark} />
            {t.appName}
          </Link>
          <nav className={styles.sections} aria-label={copy.navLabel}>
            <a href="#how-it-works">{copy.how}</a>
            <a href="#what-we-check">{copy.what}</a>
            <a href="#support-groups">{copy.groups}</a>
          </nav>
          <div className={styles.actions}>
            <button type="button" className={styles.quiet} lang={other} onClick={() => setLang(other)}>
              {other === "hi" ? "हिन्दी" : "English"}
            </button>
            <Link href="/login" className={`${styles.quiet} ${styles.login}`}>
              {copy.login}
            </Link>
            <Link href="/check" className={styles.strongSmall}>
              {copy.tryNow}
            </Link>
            <Menu />
          </div>
        </header>
      </div>

      <main>
        <div className={styles.scene}>
          {/* The colours of the scene, behind the fox. The rest of it is in front. */}
          <div className={styles.ground} aria-hidden="true">
            <div className={styles.groundHero}>
              <div />
            </div>
            <div className={styles.groundHow}>
              <HowStage ref={stage} />
            </div>
          </div>
          <div className={styles.front}>
            <div ref={track} className={styles.track}>
              <div ref={screen} className={styles.screen}>
                <section className={styles.hero}>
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
                </section>
              </div>
            </div>

            <HowItWorks ref={next} screen={nextScreen} spot={nextSpot} />
          </div>
        </div>

        {/* From here on everything lies behind the fox and its light. */}
        <div ref={rest} className={styles.rest}>
          <WhatWeCheck />
          <SupportGroups />
          <Finale />
        </div>
      </main>
      <HomeFooter />
    </div>
  );
}
