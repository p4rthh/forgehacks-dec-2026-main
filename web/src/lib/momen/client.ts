// Saved cases and sign-in, straight to Momen's public GraphQL endpoint. No admin token, ever.
// Momen's row and column rules decide what each person may do (docs/momen.md); the filters
// here only choose what to ask for.

import type { CheckResult, DocumentLanguage } from "../api/types";
import { cleanRecruiter, FACT_COLUMNS, recruiterKey, restoreComparison, stripResult } from "./strip";
import type { FactRow } from "./strip";
import type {
  CaseCountry,
  HandlingStatus,
  RecruiterDetails,
  RecruiterMatch,
  SavedCase,
  SavedCaseDetail,
  Session,
  SharedCase,
} from "./types";

export type MomenProblem =
  | "signed_out"
  | "refused"
  | "username_taken"
  | "bad_credentials"
  | "unreachable"
  | "failed";

/** Carries no server text: Momen's error messages can hold the values that were sent. */
export class MomenError extends Error {
  constructor(readonly problem: MomenProblem) {
    super(problem);
  }
}

export type SessionStore = Pick<Storage, "getItem" | "setItem" | "removeItem">;

const SESSION_KEY = "samedeal.momen.session";
const TIMEOUT_MS = 30_000;

/**
 * The token lasts 24 hours and Momen cannot revoke it, and the phone may be borrowed or shared.
 * sessionStorage survives a reload but is dropped with the tab, unlike localStorage. A cookie
 * a script cannot read would need our own server in front of Momen.
 */
function defaultStore(): SessionStore {
  try {
    if (typeof window !== "undefined" && window.sessionStorage) return window.sessionStorage;
  } catch {
    // Storage blocked: stay signed in only until the page is left.
  }
  const memory = new Map<string, string>();
  return {
    getItem: (key) => memory.get(key) ?? null,
    setItem: (key, value) => void memory.set(key, value),
    removeItem: (key) => void memory.delete(key),
  };
}

const CASE_FIELDS = "id created_at country contract_language changed_count warning_count invented handling_status";

interface CaseRow {
  id: number;
  created_at: string;
  country: CaseCountry;
  contract_language: DocumentLanguage;
  changed_count: number;
  warning_count: number;
  invented: boolean;
  handling_status: HandlingStatus;
  share?: { created_at: string } | null;
}

function savedCase(row: CaseRow, sharedAt: string | null = row.share?.created_at ?? null): SavedCase {
  return {
    id: row.id,
    openedOn: row.created_at.slice(0, 10),
    country: row.country,
    contractLanguage: row.contract_language,
    changedCount: row.changed_count,
    warningCount: row.warning_count,
    invented: row.invented,
    status: row.handling_status,
    sharedAt,
  };
}

type DetailRow = CaseRow & { facts?: FactRow[] };
const DETAIL_FIELDS = `${CASE_FIELDS} facts { ${FACT_COLUMNS.join(" ")} }`;

/** With the compared terms, so a list can say what changed without asking again for each case. */
function savedDetail(row: DetailRow, sharedAt?: string): SavedCaseDetail {
  // Without its terms a case would look like one with no changes.
  if (!row.facts) throw new MomenError("failed");
  return { ...savedCase(row, sharedAt), ...restoreComparison(row.facts) };
}

interface ShareRow {
  created_at: string;
  recruiter_name: string | null;
  recruiter_licence: string | null;
  saved_case: DetailRow | null;
}

interface GraphqlError {
  message?: string;
  extensions?: { classification?: string };
}

function problemOf(errors: GraphqlError[]): MomenProblem {
  const signedOut = ["UNAUTHENTICATED", "ACCOUNT_NOT_AUTHENTICATED"];
  if (errors.some((error) => signedOut.includes(error.extensions?.classification ?? ""))) return "signed_out";
  const kind = errors[0]?.extensions?.classification;
  if (kind === "USERNAME_ALREADY_EXISTS") return "username_taken";
  if (kind === "PASSWORD_AUTHENTICATION_FAILED" || kind === "ACCOUNT_DOES_NOT_EXIST") return "bad_credentials";
  if (kind === "TABLE_ACCESS" || kind === "PERMISSION_ERROR" || /cannot be accessed|无访问权限/.test(errors[0]?.message ?? "")) return "refused";
  return "failed";
}

export function createMomenClient(options: { url: string; store?: SessionStore; fetch?: typeof fetch }) {
  const { url } = options;
  const store = options.store ?? defaultStore();
  const send = options.fetch ?? ((input, init) => fetch(input, init));

  function session(): Session | null {
    try {
      return JSON.parse(store.getItem(SESSION_KEY) ?? "null") as Session | null;
    } catch {
      return null;
    }
  }

  function signedIn(): Session {
    const current = session();
    if (!current) throw new MomenError("signed_out");
    return current;
  }

  async function graphql<T>(token: string | null, query: string, variables: object): Promise<T> {
    let response: Response;
    try {
      response = await send(url, {
        method: "POST",
        headers: { "content-type": "application/json", ...(token ? { authorization: `Bearer ${token}` } : {}) },
        body: JSON.stringify({ query, variables }),
        credentials: "omit",
        cache: "no-store",
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
    } catch {
      throw new MomenError("unreachable");
    }
    // An expired or damaged token is answered with a bare 401 or 403.
    if (response.status === 401 || response.status === 403) {
      store.removeItem(SESSION_KEY);
      throw new MomenError("signed_out");
    }
    let body: { data?: unknown; errors?: GraphqlError[] };
    try {
      body = await response.json();
    } catch {
      throw new MomenError("failed");
    }
    if (body.errors?.length) {
      const problem = problemOf(body.errors);
      if (problem === "signed_out") store.removeItem(SESSION_KEY);
      throw new MomenError(problem);
    }
    if (!response.ok || !body.data) throw new MomenError("failed");
    return body.data as T;
  }

  const run = <T>(query: string, variables: object = {}) => graphql<T>(signedIn().token, query, variables);

  async function authenticate(username: string, password: string, register: boolean): Promise<Session> {
    type Reply = { authenticateWithUsername: { account: { id: number; permissionRoles: string[] }; jwt: { token: string } } };
    const data = await graphql<Reply>(
      null,
      `mutation ($username: String!, $password: String!, $register: Boolean!) {
        authenticateWithUsername(username: $username, password: $password, register: $register) {
          account { id permissionRoles } jwt { token }
        }
      }`,
      { username, password, register },
    );
    const { account, jwt } = data.authenticateWithUsername;
    const next = { accountId: account.id, isSupport: account.permissionRoles.includes("support_group"), token: jwt.token };
    store.setItem(SESSION_KEY, JSON.stringify(next));
    return next;
  }

  /** Children first, in one transaction: Momen refuses to delete a case that still has any. */
  async function deleteCase(id: number): Promise<boolean> {
    const data = await run<{ delete_saved_case: { affected_rows: number } }>(
      `mutation ($id: bigint!) {
        delete_case_share(where: { saved_case_id: { _eq: $id } }) { affected_rows }
        delete_case_fact(where: { saved_case_id: { _eq: $id } }) { affected_rows }
        delete_saved_case(where: { id: { _eq: $id } }) { affected_rows }
      }`,
      { id },
    );
    return data.delete_saved_case.affected_rows > 0;
  }

  async function sharedRows(): Promise<ShareRow[]> {
    const data = await run<{ case_share: ShareRow[] }>(
      `query {
        case_share(order_by: { id: desc }) {
          created_at recruiter_name recruiter_licence
          saved_case { ${DETAIL_FIELDS} }
        }
      }`,
    );
    return data.case_share;
  }

  return {
    session,

    signUp: (username: string, password: string) => authenticate(username, password, true),
    signIn: (username: string, password: string) => authenticate(username, password, false),

    /** Forgets the token here. Momen has no way to end it before it expires. */
    signOut(): void {
      store.removeItem(SESSION_KEY);
    },

    async saveCase(result: CheckResult, country: CaseCountry): Promise<number> {
      const owner = signedIn().accountId;
      const stripped = stripResult(result);
      const data = await run<{ insert_saved_case_one: { id: number } }>(
        `mutation ($object: saved_case_insert_input!) { insert_saved_case_one(object: $object) { id } }`,
        {
          object: {
            owner_account_id: owner,
            country,
            contract_language: result.documents.contract.language,
            changed_count: stripped.changedCount,
            warning_count: stripped.warningCount,
            invented: result.invented,
          },
        },
      );
      const id = data.insert_saved_case_one.id;
      if (stripped.rows.length) {
        try {
          await run(
            `mutation ($objects: [case_fact_insert_input!]!) { insert_case_fact(objects: $objects) { affected_rows } }`,
            { objects: stripped.rows.map((row) => ({ ...row, saved_case_id: id })) },
          );
        } catch (error) {
          await deleteCase(id).catch(() => false);
          throw error;
        }
      }
      return id;
    },

    async listMine(): Promise<SavedCaseDetail[]> {
      // The filter matters for a support member, who can also see shared cases of others.
      const data = await run<{ saved_case: DetailRow[] }>(
        `query ($me: bigint!) {
          saved_case(where: { owner_account_id: { _eq: $me } }, order_by: { id: desc }) {
            ${DETAIL_FIELDS} share { created_at }
          }
        }`,
        { me: signedIn().accountId },
      );
      return data.saved_case.map((row) => savedDetail(row));
    },

    /** Null when there is no such case or it is not yours to see; the two look the same. */
    async getCase(id: number): Promise<SavedCaseDetail | null> {
      const data = await run<{ saved_case: DetailRow[] }>(
        `query ($id: bigint!) {
          saved_case(where: { id: { _eq: $id } }) {
            ${DETAIL_FIELDS} share { created_at }
          }
        }`,
        { id },
      );
      const row = data.saved_case[0];
      return row ? savedDetail(row) : null;
    },

    /**
     * Turns sharing on or off. Turning it on sends the recruiter details the worker has seen and
     * agreed to (strip.ts, recruiterDraft); calling it again replaces them. Turning it off
     * deletes them.
     */
    async setSharing(
      id: number,
      sharing: { shared: false } | { shared: true; recruiter?: Partial<RecruiterDetails> },
    ): Promise<void> {
      const remove = "delete_case_share(where: { saved_case_id: { _eq: $id } }) { affected_rows }";
      if (!sharing.shared) {
        await run(`mutation ($id: bigint!) { ${remove} }`, { id });
        return;
      }
      const recruiter = cleanRecruiter(sharing.recruiter ?? {});
      await run(
        `mutation ($id: bigint!, $object: case_share_insert_input!) {
          ${remove}
          insert_case_share_one(object: $object) { id }
        }`,
        {
          id,
          object: {
            saved_case_id: id,
            recruiter_name: recruiter.name || null,
            recruiter_licence: recruiter.licence || null,
          },
        },
      );
    },

    deleteCase,

    /** Support group only: every case a worker has agreed to share. */
    async listShared(): Promise<SharedCase[]> {
      const rows = await sharedRows();
      return rows.flatMap((row) =>
        row.saved_case
          ? [
              {
                ...savedDetail(row.saved_case, row.created_at),
                sharedAt: row.created_at,
                recruiter: { name: row.recruiter_name ?? "", licence: row.recruiter_licence ?? "" },
              },
            ]
          : [],
      );
    },

    /** Support group only. False when the case is not shared (any more). */
    async setStatus(id: number, status: HandlingStatus): Promise<boolean> {
      const data = await run<{ update_saved_case: { affected_rows: number } }>(
        `mutation ($id: bigint!, $set: saved_case_set_input!) {
          update_saved_case(where: { id: { _eq: $id } }, _set: $set) { affected_rows }
        }`,
        { id, set: { handling_status: status } },
      );
      return data.update_saved_case.affected_rows > 0;
    },

    /** Support group only: other shared cases naming the same recruiter or licence. */
    async recruiterMatches(id: number): Promise<RecruiterMatch[]> {
      const rows = await sharedRows();
      const target = rows.find((row) => row.saved_case?.id === id);
      if (!target) return [];
      const name = recruiterKey(target.recruiter_name);
      const licence = recruiterKey(target.recruiter_licence);
      return rows.flatMap((row): RecruiterMatch[] => {
        const other = row.saved_case;
        if (!other || other.id === id) return [];
        const matchedOn: RecruiterMatch["matchedOn"] = [];
        if (name && recruiterKey(row.recruiter_name) === name) matchedOn.push("name");
        if (licence && recruiterKey(row.recruiter_licence) === licence) matchedOn.push("licence");
        if (!matchedOn.length) return [];
        return [
          {
            caseId: other.id,
            openedOn: other.created_at.slice(0, 10),
            changedFacts: (other.facts ?? []).filter((f) => f.status === "changed").map((f) => f.fact),
            certainty: "possible match",
            matchedOn,
          },
        ];
      });
    },
  };
}

export type MomenClient = ReturnType<typeof createMomenClient>;
