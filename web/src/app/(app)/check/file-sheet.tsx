"use client";

import { useEffect, useState } from "react";
import { FileIcon } from "@/components/icons";
import { useLanguage } from "@/components/language";
import styles from "./check.module.css";

/** A chosen file as a small sheet: what it looks like, its name, and a way to take it off. */
export function FileSheet({ file, onRemove }: { file: File; onRemove: () => void }) {
  const { t } = useLanguage();
  const [picture, setPicture] = useState<string | null>(null);

  useEffect(() => {
    if (!file.type.startsWith("image/")) return;
    const url = URL.createObjectURL(file);
    setPicture(url);
    return () => {
      URL.revokeObjectURL(url);
      setPicture(null);
    };
  }, [file]);

  return (
    <div className={styles.file} data-testid="file">
      <span className={styles.thumb}>
        {/* A picture the browser cannot open shows the plain sheet instead. */}
        {picture ? <img src={picture} alt="" onError={() => setPicture(null)} /> : <FileIcon />}
      </span>
      <div>
        <p className={styles.fileName}>{file.name}</p>
        <p className={styles.fileSize}>{t.upload.fileSize(file.size)}</p>
        <button
          type="button"
          className={`button ${styles.remove}`}
          onClick={onRemove}
          aria-label={t.upload.removeFile(file.name)}
        >
          {t.upload.remove}
        </button>
      </div>
    </div>
  );
}
