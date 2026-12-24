"use client";

import { useCallback, useEffect, useState } from "react";
import { getBrief, type Brief } from "./index";
import { requestBrief, type BriefCaseData } from "./service";

const serviceUrl = (process.env.NEXT_PUBLIC_SAMEDEAL_API_URL ?? "").trim().replace(/\/+$/, "");

export type BriefState =
  | { state: "loading" }
  | { state: "failed"; offline: boolean }
  | { state: "ready"; brief: Brief | null };

/**
 * The draft brief for a shared case. A built-in invented case (no saved number) keeps its stored sample and needs
 * no service. A saved case is asked for from the check service; without one there is no draft.
 */
export function useBrief(item: BriefCaseData & { savedId: number | null }, related: readonly BriefCaseData[]) {
  const [turn, setTurn] = useState(0);
  const [held, setHeld] = useState<{ key: string; value: BriefState } | null>(null);
  const ask = item.savedId !== null && serviceUrl !== "" && item.country !== null;
  const key = `${item.id}:${turn}`;

  useEffect(() => {
    if (!ask) return;
    let cancelled = false;
    void requestBrief(item, related, serviceUrl).then((reply) => {
      if (cancelled) return;
      setHeld({
        key,
        value: reply.ok ? { state: "ready", brief: reply.brief } : { state: "failed", offline: reply.offline },
      });
    });
    return () => {
      cancelled = true;
    };
    // `key` names the request. The case is as it was when the page loaded.
  }, [key, ask]);

  const retry = useCallback(() => setTurn((n) => n + 1), []);
  const request: BriefState = !ask
    ? { state: "ready", brief: item.savedId === null ? getBrief(item.id) : null }
    : held?.key === key
      ? held.value
      : { state: "loading" };
  return { request, retry };
}
