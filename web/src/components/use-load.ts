"use client";

import { useEffect, useState } from "react";

export type Loaded<T> = { state: "loading" } | { state: "error" } | { state: "ready"; data: T };

/** Runs a client call when `key` changes. */
export function useLoad<T>(key: string, load: () => Promise<T>): Loaded<T> {
  const [result, setResult] = useState<{ key: string; value: Loaded<T> } | null>(null);

  useEffect(() => {
    let cancelled = false;
    load().then(
      (data) => !cancelled && setResult({ key, value: { state: "ready", data } }),
      () => !cancelled && setResult({ key, value: { state: "error" } }),
    );
    return () => {
      cancelled = true;
    };
    // `key` identifies the request; `load` is a fresh closure on every render.
  }, [key]);

  return result?.key === key ? result.value : { state: "loading" };
}
