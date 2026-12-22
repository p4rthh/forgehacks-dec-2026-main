"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import { ARCTIC } from "@/fox/look";
import type { FoxController } from "@/fox/stage";
import styles from "./home.module.css";

type Props = {
  /** The box the fox sits in. */
  spot: RefObject<HTMLElement | null>;
  /** What it reads. */
  text: RefObject<HTMLElement | null>;
  /** The links at the top. It ducks under them, or under the words when those are above it. */
  bar: RefObject<HTMLElement | null>;
  /** Hands over the running fox, and `null` when it goes. */
  onFox?: (fox: FoxController | null) => void;
};

/** The full-window canvas. Loads three.js after the page is readable; without WebGL it stays empty. */
export function FoxCanvas({ spot, text, bar, onFox }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [ready, setReady] = useState(false);
  const fox = useRef<FoxController | null>(null);
  const latest = useRef(onFox);

  useEffect(() => {
    latest.current = onFox;
  }, [onFox]);

  useEffect(() => {
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let run = 0;

    function stop() {
      fox.current?.dispose();
      fox.current = null;
      latest.current?.(null);
    }

    async function begin() {
      const mine = ++run;
      stop();
      const { createStage } = await import("@/fox/stage");
      if (mine !== run || !canvas.current || !spot.current) return;
      try {
        fox.current = createStage(canvas.current, {
          look: ARCTIC,
          spot: spot.current,
          autoScan: () => text.current,
          ceiling: () => {
            const links = bar.current?.getBoundingClientRect().bottom ?? 0;
            // On narrow screens the words are above it, not beside it.
            const words = text.current?.parentElement?.getBoundingClientRect(), own = spot.current?.getBoundingClientRect();
            return words && own && own.top > words.top + words.height / 2 ? words.bottom + 8 : links;
          },
          still: motion.matches,
          onReady: () => setReady(true),
        });
        latest.current?.(fox.current);
      } catch {
        // No WebGL: the words and buttons are the page.
      }
    }

    begin();
    motion.addEventListener("change", begin);
    return () => {
      run++;
      motion.removeEventListener("change", begin);
      stop();
    };
  }, [spot, text, bar]);

  return <canvas ref={canvas} className={styles.canvas} data-ready={ready || undefined} aria-hidden="true" />;
}
