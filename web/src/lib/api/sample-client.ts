import type { SameDealClient } from "./client";
import { CASES, EXAMPLE, EXAMPLE_RESULT } from "./sample-data";
import { ReaderNotConnectedError, type ReadingState } from "./types";

const READING_MS = 900;
const startedAt = new Map<string, number>();

function assertKnownCheck(id: string): void {
  if (id !== EXAMPLE_RESULT.id) throw new Error(`Unknown check: ${id}`);
}

export const sampleClient: SameDealClient = {
  async getExample() {
    return EXAMPLE;
  },

  async startCheck(input) {
    // Showing sample results for someone's real documents would mislead them.
    if (input.kind !== "example") throw new ReaderNotConnectedError();
    startedAt.set(EXAMPLE_RESULT.id, Date.now());
    return { id: EXAMPLE_RESULT.id };
  },

  async getProgress(id) {
    assertKnownCheck(id);
    const start = startedAt.get(id) ?? Date.now();
    startedAt.set(id, start);
    const elapsed = Date.now() - start;
    const state = (from: number): ReadingState =>
      elapsed >= from + READING_MS ? "done" : elapsed >= from ? "reading" : "waiting";
    return { id, invented: true, reading_a: state(0), reading_b: state(READING_MS) };
  },

  async getResult(id) {
    assertKnownCheck(id);
    return EXAMPLE_RESULT;
  },

  async listCases() {
    return CASES.map(({ result: _result, recruiter: _recruiter, ...summary }) => summary);
  },

  async getCase(id) {
    return CASES.find((c) => c.id === id) ?? null;
  },
};
