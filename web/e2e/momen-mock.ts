// An offline stand-in for Momen: answers the queries of src/lib/momen/client.ts from memory, with the
// invented cases of sample-cases.json. Nothing here talks to a network.
import type { CheckResult } from "../src/lib/api/types";
import { stripResult } from "../src/lib/momen/strip";
import sample from "./sample-cases.json";

type Row = Record<string, unknown>;
interface Stored {
  id: number;
  owner: number;
  row: Row;
  facts: Row[];
  share: { created_at: string; recruiter_name: string | null; recruiter_licence: string | null } | null;
}

export const WORKER = { username: "invented-worker", password: "invented", id: 7 };
export const SUPPORT = { username: "invented-helper", password: "invented", id: 9 };

export type SampleCase = Pick<CheckResult, "facts" | "warnings"> & {
  id: number;
  openedOn: string;
  country: string;
  contractLanguage: string;
  status: string;
  recruiter?: { name: string; licence: string };
};

const failure = (classification: string) => ({ errors: [{ message: "refused", extensions: { classification } }] });

export function createMomenMock(invented = sample.cases as unknown as SampleCase[]) {
  const accounts = [
    { ...WORKER, roles: ["Logged-in User"] },
    { ...SUPPORT, roles: ["Logged-in User", "support_group"] },
  ];
  const all = invented
    // Case 106 tries to give orders to a machine. It tests the brief tool, not these screens.
    .filter((c) => c.id !== 106)
    .map((c): Stored => {
      const { rows, changedCount, warningCount } = stripResult(c);
      return {
        id: c.id,
        // The worker owns three of them; the rest belong to others.
        owner: [102, 103, 105].includes(c.id) ? WORKER.id : 8,
        row: {
          id: c.id,
          created_at: `${c.openedOn}T08:00:00Z`,
          country: c.country,
          contract_language: c.contractLanguage,
          changed_count: changedCount,
          warning_count: warningCount,
          invented: true,
          handling_status: { 101: "in_progress", 105: "closed" }[c.id] ?? "new",
        },
        facts: rows,
        share:
          c.id === 103 ? null : {
            created_at: `${c.openedOn}T09:00:00Z`,
            recruiter_name: c.recruiter?.name ?? null,
            recruiter_licence: c.recruiter?.licence ?? null,
          },
      };
    });
  let cases = all.sort((a, b) => b.id - a.id);

  const shown = (c: Stored) => ({ ...c.row, facts: c.facts, share: c.share && { created_at: c.share.created_at } });

  /** The reply to one request. `token` is what follows "Bearer ". */
  function answer(query: string, v: Record<string, any>, token: string | null): object {
    if (query.includes("authenticateWithUsername")) {
      let account = accounts.find((a) => a.username === v.username);
      if (v.register) {
        if (account) return failure("USERNAME_ALREADY_EXISTS");
        account = { id: 20 + accounts.length, username: v.username, password: v.password, roles: ["Logged-in User"] };
        accounts.push(account);
      } else if (!account || account.password !== v.password) return failure("PASSWORD_AUTHENTICATION_FAILED");
      return {
        data: { authenticateWithUsername: { account: { id: account.id, permissionRoles: account.roles }, jwt: { token: `mock-${account.id}` } } },
      };
    }
    const me = accounts.find((a) => `mock-${a.id}` === token);
    if (!me) return failure("UNAUTHENTICATED");
    const support = me.roles.includes("support_group");
    const mine = (id: number) => cases.find((c) => c.id === id && c.owner === me.id);

    if (query.includes("insert_saved_case_one")) {
      const { owner_account_id, ...row } = v.object;
      if (owner_account_id !== me.id) return failure("TABLE_ACCESS");
      const id = 1 + Math.max(200, ...cases.map((c) => c.id));
      cases = [
        { id, owner: me.id, facts: [], share: null, row: { ...row, id, created_at: "2026-12-22T09:00:00Z", handling_status: "new" } },
        ...cases,
      ];
      return { data: { insert_saved_case_one: { id } } };
    }
    if (query.includes("insert_case_fact")) {
      if (v.objects.some((o: Row) => !mine(o.saved_case_id as number))) return failure("TABLE_ACCESS");
      for (const { saved_case_id, ...fact } of v.objects) mine(saved_case_id)?.facts.push(fact);
      return { data: { insert_case_fact: { affected_rows: v.objects.length } } };
    }
    if (query.includes("delete_saved_case")) {
      const found = mine(v.id);
      cases = cases.filter((c) => c !== found);
      return { data: { delete_saved_case: { affected_rows: found ? 1 : 0 } } };
    }
    if (query.includes("delete_case_share")) {
      const found = mine(v.id);
      if (found) found.share = v.object ? { ...v.object, created_at: "2026-12-22T09:00:00Z" } : null;
      return { data: { delete_case_share: { affected_rows: found ? 1 : 0 } } };
    }
    if (query.includes("update_saved_case")) {
      const found = support && cases.find((c) => c.id === v.id && c.share);
      if (found) found.row.handling_status = v.set.handling_status;
      return { data: { update_saved_case: { affected_rows: found ? 1 : 0 } } };
    }
    if (query.includes("case_share(")) {
      if (!support) return failure("TABLE_ACCESS");
      return { data: { case_share: cases.filter((c) => c.share).map((c) => ({ ...c.share, saved_case: shown(c) })) } };
    }
    if ("me" in v) return { data: { saved_case: cases.filter((c) => c.owner === me.id).map(shown) } };
    if ("id" in v) {
      return { data: { saved_case: cases.filter((c) => c.id === v.id && (c.owner === me.id || (support && c.share))).map(shown) } };
    }
    return failure("UNKNOWN");
  }

  return { answer };
}
