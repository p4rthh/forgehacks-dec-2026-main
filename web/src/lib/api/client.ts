// The only way screens get data.
//
// Example and support-group data come from the generated demo (sample-client.ts).
// Uploads go to the real check service when NEXT_PUBLIC_SAMEDEAL_API_URL is set
// (for example http://localhost:8000). When it is not set, uploads say so.

import { sampleClient } from "./sample-client";
import { createServiceClient } from "./service-client";
import { ReaderNotConnectedError } from "./types";
import type { CaseRecord, CaseSummary, CheckInput, CheckProgress, CheckResult, Example } from "./types";

export { ReaderNotConnectedError, ServiceError } from "./types";

export interface SameDealClient {
  getExample(): Promise<Example>;
  startCheck(input: CheckInput): Promise<{ id: string }>;
  getProgress(id: string): Promise<CheckProgress>;
  getResult(id: string): Promise<CheckResult>;
  listCases(): Promise<CaseSummary[]>;
  getCase(id: string): Promise<CaseRecord | null>;
}

const baseUrl = (process.env.NEXT_PUBLIC_SAMEDEAL_API_URL ?? "").trim().replace(/\/+$/, "");
const service = baseUrl ? createServiceClient(baseUrl) : null;

/** False when no service is configured: only the demo works. */
export const serviceConnected = service !== null;

export const api: SameDealClient = {
  ...sampleClient,

  async startCheck(input) {
    if (input.kind === "example") return sampleClient.startCheck(input);
    if (!service) throw new ReaderNotConnectedError();
    return service.startCheck(input);
  },

  async getProgress(id) {
    return service?.owns(id) ? service.getProgress(id) : sampleClient.getProgress(id);
  },

  async getResult(id) {
    return service?.owns(id) ? service.getResult(id) : sampleClient.getResult(id);
  },
};
