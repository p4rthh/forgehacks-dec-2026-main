"use client";

import { useEffect, useState } from "react";
import { useLanguage } from "@/components/language";
import styles from "./message.module.css";

/** The picture the person chose. One the browser cannot open shows its name instead. */
export function Picture({ file }: { file: File }) {
  const { t } = useLanguage();
  const [address, setAddress] = useState<string | null>(null);

  useEffect(() => {
    const url = URL.createObjectURL(file);
    setAddress(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  return address ? (
    <img className={styles.picture} src={address} alt={t.message.picture} onError={() => setAddress(null)} />
  ) : (
    <p>{file.name}</p>
  );
}
