"use client";

import { useEffect, useRef } from "react";
import styles from "./message.module.css";

/** The heading of a step. When a step opens it takes the focus, so a screen reader says where the person is. */
export function StepTitle({ children, focus = true, long = false }: { children: string; focus?: boolean; long?: boolean }) {
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (focus) title.current?.focus({ preventScroll: true });
  }, [focus, children]);
  return (
    <h1 ref={title} tabIndex={-1} className={styles.title} data-long={long || undefined}>
      {children}
    </h1>
  );
}
