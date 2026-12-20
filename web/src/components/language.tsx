"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { COPY, type Copy, type Lang } from "@/copy";

const STORAGE_KEY = "samedeal.lang";

const LanguageContext = createContext<{ lang: Lang; t: Copy; setLang: (lang: Lang) => void } | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>("en");

  // Read the saved choice after mount so server and client first render match.
  useEffect(() => {
    try {
      if (localStorage.getItem(STORAGE_KEY) === "hi") setLang("hi");
    } catch {
      // Storage can be blocked; English stays.
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const choose = (next: Lang) => {
    setLang(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // The choice then lasts until the page is closed.
    }
  };

  return (
    <LanguageContext.Provider value={{ lang, t: COPY[lang], setLang: choose }}>{children}</LanguageContext.Provider>
  );
}

export function useLanguage() {
  const value = useContext(LanguageContext);
  if (!value) throw new Error("useLanguage needs LanguageProvider");
  return value;
}
