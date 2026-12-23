"use client";

import { useEffect, useRef } from "react";
import { useLanguage } from "@/components/language";
import styles from "./support-groups.module.css";

/** A case being handed over: the switch goes on, the card moves across, and what the group never sees stays behind. */
export function SupportGroups() {
  const { t } = useLanguage();
  const { groups, share } = t.home;
  const picture = useRef<HTMLDivElement>(null);

  // Once, when it arrives. Without this it is simply the finished picture.
  useEffect(() => {
    const el = picture.current;
    if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    el.dataset.play = "wait";
    const seen = new IntersectionObserver(
      (entries) => {
        // Several may have gathered on a busy page: only the last is how things are.
        const entry = entries[entries.length - 1];
        // More than half of it, or as much as a low window can hold.
        const enough = Math.min(entry.boundingClientRect.height * 0.55, window.innerHeight * 0.6);
        const { top } = entry.boundingClientRect;
        if (el.dataset.play === "wait" && entry.isIntersecting && (entry.intersectionRect.height >= enough || top <= 0)) el.dataset.play = "on";
        // Out of the window again: finished, whatever was still on its way.
        else if (!entry.isIntersecting && (el.dataset.play === "on" || top <= 0)) {
          el.dataset.play = "done";
          seen.disconnect();
        }
      },
      { threshold: Array.from({ length: 21 }, (_, i) => i / 20) },
    );
    seen.observe(el);
    return () => {
      seen.disconnect();
      delete el.dataset.play;
    };
  }, []);

  return (
    <section id="support-groups" className={styles.section} aria-labelledby="groups-title">
      <div className={styles.text}>
        <h2 id="groups-title" className={styles.title}>
          {groups}
        </h2>
        <div>
          <p className={styles.line}>{share.line}</p>
          <p className={styles.control}>{share.control}</p>
        </div>
      </div>
      <div ref={picture} className={styles.picture}>
        <div className={styles.side}>
          <h3 className={styles.name}>{share.keeps}</h3>
          <div className={styles.inside}>
            <ul className={styles.stays}>
              {share.keepsItems.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        </div>
        <div className={styles.between} aria-hidden="true">
          <span className={styles.switch}>
            <span className={styles.knob} />
          </span>
          <span className={styles.on}>{share.on}</span>
        </div>
        <div className={`${styles.side} ${styles.group}`}>
          <h3 className={styles.name}>{share.sees}</h3>
          <div className={styles.inside}>
            <ul className={styles.card}>
              {share.seesItems.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}
