"use client";

import { useCallback, useEffect, useState } from "react";
import { MomenError } from "@/lib/momen";

export type Request<T> =
  | { state: "loading" }
  | { state: "signedOut" }
  | { state: "error"; offline: boolean }
  | { state: "ready"; data: T };

/** Loads when `key` changes. Unlike useLoad it can try again, and tells "log in first" and "no internet" apart. */
export function useRequest<T>(key: string, load: () => Promise<T>) {
  const [turn, setTurn] = useState(0);
  const [held, setHeld] = useState<{ key: string; value: Request<T> } | null>(null);
  const id = `${key}:${turn}`;

  useEffect(() => {
    let cancelled = false;
    const settle = (value: Request<T>) => !cancelled && setHeld({ key: id, value });
    load().then(
      (data) => settle({ state: "ready", data }),
      (error) => {
        const problem = error instanceof MomenError ? error.problem : null;
        settle(problem === "signed_out" ? { state: "signedOut" } : { state: "error", offline: problem === "unreachable" });
      },
    );
    return () => {
      cancelled = true;
    };
    // `id` names the request; `load` is new on every render.
  }, [id]);

  const retry = useCallback(() => setTurn((n) => n + 1), []);
  const request: Request<T> = held?.key === id ? held.value : { state: "loading" };
  return { request, retry };
}
