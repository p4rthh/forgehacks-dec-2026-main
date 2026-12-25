"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import type { FoxMood, LoginScene } from "./login-scene";
import styles from "./login.module.css";

type Props = {
  /** The box the fox sits in. */
  spot: RefObject<HTMLElement | null>;
  mood: FoxMood;
  /** The field it watches. */
  watching: RefObject<HTMLInputElement | null>;
  /** How much is written in it, so its eyes can follow the words. */
  typed: number;
  /** Goes up by one each time something goes wrong. */
  errors: number;
};

/** Where the next letter lands, roughly, as a window point. */
function caret(input: HTMLInputElement, typed: number) {
  const box = input.getBoundingClientRect();
  return { x: box.left + Math.min(box.width - 16, 16 + typed * 11), y: box.top + box.height / 2 };
}

/** The 3D picture. Loads after the form can be used; without WebGL the drawn one stays. */
export function LoginCanvas({ spot, mood, watching, typed, errors }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<LoginScene | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let run = 0;
    async function begin() {
      const mine = ++run;
      scene.current?.dispose();
      scene.current = null;
      // The mood is sent again once the new one is ready; if there is none, the drawn fox shows.
      setReady(false);
      try {
        const { createLoginScene } = await import("./login-scene");
        if (mine !== run || !canvas.current || !spot.current) return;
        scene.current = createLoginScene(canvas.current, {
          spot: spot.current,
          still: motion.matches,
          onReady: () => mine === run && setReady(true),
        });
      } catch {
        // No WebGL, or the file did not load: the form is the page.
      }
    }
    begin();
    motion.addEventListener("change", begin);
    return () => {
      run++;
      motion.removeEventListener("change", begin);
      scene.current?.dispose();
      scene.current = null;
    };
  }, [spot]);

  useEffect(() => {
    scene.current?.set(mood, mood === "watch" && watching.current ? caret(watching.current, typed) : undefined);
  }, [mood, typed, watching, ready]);

  useEffect(() => {
    if (errors) scene.current?.startle();
  }, [errors]);

  return <canvas ref={canvas} className={styles.canvas} data-ready={ready || undefined} data-mood={mood} aria-hidden="true" />;
}
