"use client";

import type { Ref, RefObject } from "react";
import { useLanguage } from "@/components/language";
import { STILLS } from "@/fox/story/script";
import { BigPhone } from "./big-phone";
import styles from "./how-it-works.module.css";

type Props = {
  ref: Ref<HTMLElement>;
  /** What stays in the window while the steps go by. */
  screen: RefObject<HTMLDivElement | null>;
  /** Where the fox stands. */
  spot: RefObject<HTMLDivElement | null>;
};

/**
 * Three steps, acted out by the fox and the big phone. Where nothing can move there is a still picture for each step.
 * The story marks the step that is playing with `data-now`.
 */
export function HowItWorks({ ref, screen, spot }: Props) {
  const { t } = useLanguage();
  const { how, steps, film } = t.home;

  return (
    <section ref={ref} id="how-it-works" className={styles.section} aria-labelledby="how-title">
      <div ref={screen} className={styles.screen}>
        <div className={styles.text}>
          <h2 id="how-title" className={styles.title}>
            {how}
          </h2>
          <ol className={styles.steps}>
            {steps.map((step, i) => (
              <li key={i} className={styles.step} data-step={i} data-now={i === 0 || undefined}>
                <h3 className={styles.name}>{step.title}</h3>
                <p className={styles.told}>{step.line}</p>
                <div className={styles.still}>
                  <BigPhone at={STILLS[i]} />
                </div>
              </li>
            ))}
          </ol>
          <p className={styles.invented}>
            {film.invented}
            <span className={styles.told}> {film.told}</span>
          </p>
        </div>
        <div ref={spot} className={styles.spot} aria-hidden="true" />
      </div>
    </section>
  );
}

/** The big phone lies in the ground of the page: under the fox and its light, and in the window for as long as the steps. */
export function HowStage({ ref }: { ref: Ref<HTMLDivElement> }) {
  return (
    <div ref={ref} className={styles.stage}>
      <div className={styles.place}>
        <BigPhone />
      </div>
    </div>
  );
}
