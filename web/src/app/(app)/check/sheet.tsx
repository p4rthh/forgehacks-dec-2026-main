"use client";

import { useState, type ClipboardEvent, type DragEvent, type ReactNode } from "react";
import styles from "./check.module.css";

/** One of the two white papers. A file can be dropped or pasted anywhere on it. */
export function Sheet({
  title,
  onFile,
  children,
}: {
  title: string;
  /** Not given for the example, whose papers cannot be changed. */
  onFile?: (file: File, count: number) => void;
  children: ReactNode;
}) {
  const [over, setOver] = useState(false);

  const take = (files: FileList) => {
    if (!files.length || !onFile) return false;
    onFile(files[0], files.length);
    return true;
  };

  const drop = onFile && {
    onDragOver: (event: DragEvent) => {
      event.preventDefault();
      setOver(true);
    },
    onDragLeave: (event: DragEvent) => {
      if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
    },
    onDrop: (event: DragEvent) => {
      event.preventDefault();
      setOver(false);
      take(event.dataTransfer.files);
    },
    onPaste: (event: ClipboardEvent) => {
      // Text copied from a document can carry a picture of itself: then the text is what was meant.
      if (event.clipboardData.getData("text/plain")) return;
      if (take(event.clipboardData.files)) event.preventDefault();
    },
  };

  return (
    <section className={`card ${styles.sheet}`} data-over={over || undefined} {...drop}>
      <h2 className={styles.sheetTitle}>{title}</h2>
      {children}
    </section>
  );
}
