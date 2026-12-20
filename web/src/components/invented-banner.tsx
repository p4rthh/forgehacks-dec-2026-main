"use client";

import { useLanguage } from "./language";

export function InventedBanner() {
  const { t } = useLanguage();
  return <p className="banner">{t.invented}</p>;
}
