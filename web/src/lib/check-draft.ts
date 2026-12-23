import type { ServiceError } from "./api/types";

/**
 * What is on the new-check screen, kept while the person is on another screen, so that nothing has to be
 * chosen again after a check fails. In memory only: gone when the tab is closed or reloaded.
 */
export interface CheckDraft {
  offerText: string;
  offerPicture: File | null;
  contract: File | null;
  /** Why the last check failed, for the new-check screen to say. */
  problem: ServiceError | "failed" | null;
}

const EMPTY: CheckDraft = { offerText: "", offerPicture: null, contract: null, problem: null };

let draft = EMPTY;

export const readDraft = (): CheckDraft => draft;
export function keepDraft(change: Partial<CheckDraft>): void {
  draft = { ...draft, ...change };
}
export function clearDraft(): void {
  draft = EMPTY;
}
