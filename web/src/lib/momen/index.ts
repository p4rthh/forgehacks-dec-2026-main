// Entry point for the screens. Set NEXT_PUBLIC_MOMEN_GRAPHQL_URL to the project's public
// GraphQL endpoint (docs/momen.md). Without it there are no accounts and nothing is saved.

import { createMomenClient } from "./client";

export { createMomenClient, MomenError } from "./client";
export type { MomenClient, MomenProblem, SessionStore } from "./client";
export { cleanRecruiter, recruiterDraft, recruiterKey, stripResult } from "./strip";
export * from "./types";

const url = (process.env.NEXT_PUBLIC_MOMEN_GRAPHQL_URL ?? "").trim();

/** Null when no Momen project is configured. */
export const momen = url ? createMomenClient({ url }) : null;
