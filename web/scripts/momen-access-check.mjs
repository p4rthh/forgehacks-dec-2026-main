// Tries every forbidden action against the REAL Momen project and fails if one gets through.
// Makes two invented workers and one invented support member, then removes what it can.
// Never run in CI. See docs/momen.md for how to run it.
//   NEXT_PUBLIC_MOMEN_GRAPHQL_URL  the public endpoint
//   MOMEN_CLI_DIR                  a folder where `momen-mcp project set-current` was run. Used only
//                                  to give the support role, to check the result, and to clean up.
import { execFileSync } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";

import client from "../.momen-test/momen/client.js";

const { createMomenClient } = client;
const URL_ = process.env.NEXT_PUBLIC_MOMEN_GRAPHQL_URL;
const CLI_DIR = process.env.MOMEN_CLI_DIR;
if (!URL_ || !CLI_DIR) throw new Error("Set NEXT_PUBLIC_MOMEN_GRAPHQL_URL and MOMEN_CLI_DIR");

const run = randomBytes(3).toString("hex");
const RECRUITER = `Invented Agency ${run}`;
const LICENCE_A = `INV-A-${run}`;
const LICENCE_B = `INV-B-${run}`;

const lines = [];
let failed = 0;
const gaps = [];

function note(ok, actor, via, what, evidence) {
  if (!ok) failed += 1;
  lines.push(`${ok ? "PASS" : "FAIL"} | ${actor} | ${via} | ${what} | ${evidence}`);
  console.log(lines.at(-1));
}

function gap(actor, what, evidence) {
  gaps.push(`GAP  | ${actor} | ${what} | ${evidence}`);
  console.log(gaps.at(-1));
}

const redact = (text) => text.replace(/eyJ[\w-]+\.[\w-]+\.[\w-]+/g, "<token>");

async function gql(token, query, variables = {}) {
  const response = await fetch(URL_, {
    method: "POST",
    headers: { "content-type": "application/json", ...(token ? { authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify({ query, variables }),
  });
  const text = await response.text();
  let body = {};
  try {
    body = JSON.parse(text);
  } catch {
    // Not JSON: the status says it all.
  }
  return { status: response.status, body, text };
}

function evidence({ status, body }) {
  const error = body.errors?.[0];
  const why = error ? (error.extensions?.classification ?? error.message) : null;
  const data = body.data ? JSON.stringify(body.data) : null;
  return redact(`HTTP ${status}${why ? `; ${why}` : ""}${data ? `; data=${data}` : ""}`).slice(0, 180);
}

// The ways Momen says no. Any other error (a typo here, a crash there) is not a refusal.
const DENIALS = new Set([
  "TABLE_ACCESS",
  "PERMISSION_ERROR",
  "UNAUTHENTICATED",
  "ACCOUNT_NOT_AUTHENTICATED",
  "NORMAL_USER_BATCH_DELETE",
  "ENTITY_DOES_NOT_EXIST",
]);
const denial = (error) =>
  DENIALS.has(error.extensions?.classification) || /cannot be accessed|无访问权限/.test(error.message ?? "");

function empty(value) {
  // false and 0 are answers of "nothing happened"; true and any other number are not.
  if (value === null || value === false || value === 0) return true;
  if (typeof value !== "object") return false;
  if (Array.isArray(value)) return value.length === 0;
  if (value.affected_rows === 0) return true;
  // A count of 0 is still a count: only a withheld one is a refusal.
  if (Object.hasOwn(value, "aggregate")) return value.aggregate === null || value.aggregate.count === null;
  // A refused *_by_pk lookup answers with the fields asked for, all null.
  return Object.values(value).every((field) => field === null);
}

/** True when the reply handed over no row and changed no row. */
function nothing({ status, body }) {
  if (status === 401 || status === 403) return true;
  if (status !== 200) return false;
  const errors = body.errors ?? [];
  if (!errors.every(denial)) return false;
  if (!body.data) return errors.length > 0;
  return Object.keys(body.data).length > 0 && Object.values(body.data).every(empty);
}

/**
 * True when a watch on the fees answered, and either refused or sent rows without this case.
 * Silence, a timeout or a socket error proves nothing.
 */
function withheld(messages, id) {
  const last = messages.at(-1);
  if (last?.type === "error") {
    const errors = [last.payload].flat();
    return errors.every((error) => !!error && denial(error));
  }
  if (last?.type !== "next") return false;
  const errors = last.payload?.errors ?? [];
  if (!errors.every(denial)) return false;
  const rows = last.payload?.data?.case_fact;
  if (!Array.isArray(rows)) return !rows && errors.length > 0;
  return rows.every((row) => Number.isFinite(Number(row?.saved_case_id)) && Number(row.saved_case_id) !== Number(id));
}

/** Expects Momen's schema not to offer this at all; `name` is what it must say it does not know. */
async function absent(actor, what, token, query, name) {
  const reply = await gql(token, query);
  const error = reply.body.errors?.[0];
  note(error?.extensions?.classification === "ValidationError" && error.message.includes(name), actor, "raw", what, evidence(reply));
}

/** A real GraphQL answer, so that what is missing from it was withheld and not lost to a failure. */
const answered = ({ status, body }) => status === 200 && !!body.data && (body.errors ?? []).every(denial);

/** Expects the request to get nothing at all. */
async function refused(actor, what, token, query, variables) {
  const reply = await gql(token, query, variables);
  note(nothing(reply), actor, "raw", what, evidence(reply));
  return reply;
}

/** Expects a client call to throw one of Momen's refusals. */
async function rejects(actor, what, call) {
  try {
    const value = await call();
    note(false, actor, "client", what, `returned ${JSON.stringify(value)?.slice(0, 120)}`);
  } catch (error) {
    note(["refused", "signed_out"].includes(error.problem), actor, "client", what, `MomenError ${error.problem}`);
  }
}

async function returns(actor, what, call, ok) {
  try {
    const value = await call();
    note(ok(value), actor, "client", what, redact(JSON.stringify(value) ?? "undefined").slice(0, 180));
  } catch (error) {
    note(false, actor, "client", what, `MomenError ${error.problem ?? error.message}`);
  }
}

/** Admin GraphQL through the official CLI. Never used for a check that stands for a user. */
function admin(query) {
  const out = execFileSync(
    "npx",
    ["-y", "momen-mcp@2.9.5", "runtime", "graphql", "--args", JSON.stringify({ query, variables: {} })],
    { cwd: CLI_DIR, encoding: "utf8", timeout: 90_000, stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, MCP_LOG_FILE: "off" } },
  );
  return JSON.parse(out.slice(out.indexOf("{")));
}

/** What a watch received, as text. `heard` is also given each message as it arrived. */
function subscribe(token, query, ms = 8000, heard = []) {
  return new Promise((resolve) => {
    const socket = new WebSocket(URL_.replace(/^http/, "ws").replace("graphql-v2", "graphql-subscription"), "graphql-transport-ws");
    const got = [];
    const done = () => {
      clearTimeout(timer);
      socket.close();
      resolve(redact(got.join(" ")));
    };
    const timer = setTimeout(done, ms);
    socket.onopen = () => socket.send(JSON.stringify({ type: "connection_init", payload: token ? { authToken: token } : {} }));
    socket.onerror = () => {
      got.push("socket error");
      done();
    };
    socket.onmessage = ({ data }) => {
      const message = JSON.parse(data);
      if (message.type === "connection_ack") {
        socket.send(JSON.stringify({ id: "1", type: "subscribe", payload: { query } }));
      } else if (message.type !== "ping") {
        got.push(JSON.stringify(message));
        heard.push(message);
        if (["next", "error", "complete"].includes(message.type)) done();
      }
    };
  });
}

function actor(label) {
  const memory = new Map();
  const api = createMomenClient({
    url: URL_,
    store: {
      getItem: (key) => memory.get(key) ?? null,
      setItem: (key, value) => void memory.set(key, value),
      removeItem: (key) => void memory.delete(key),
    },
  });
  return {
    label,
    api,
    username: `invented-check-${label}-${run}`,
    password: randomBytes(18).toString("base64url"),
    get token() {
      return api.session().token;
    },
    get id() {
      return api.session().accountId;
    },
  };
}

const demo = JSON.parse(readFileSync(new URL("../src/lib/api/demo-data.json", import.meta.url), "utf8")).result;
const result = { ...demo, invented: true };

const A = actor("worker-a");
const B = actor("worker-b");
const S = actor("support");
let supportRoleId = null;
let supportRoleUuid = null;

const INSERT_CASE = (owner, extra = "") =>
  `mutation { insert_saved_case_one(object: { ${owner === null ? "" : `owner_account_id: ${owner},`} country: SA,
    contract_language: ar, changed_count: 0, warning_count: 0, invented: true ${extra} }) { id } }`;
const INSERT_FACT = (id) =>
  `mutation { insert_case_fact(objects: [{ saved_case_id: ${id}, fact: total_pay, status: same, promise_status: read,
    contract_status: read }]) { affected_rows } }`;
const INSERT_SHARE = (id) =>
  `mutation { insert_case_share_one(object: { saved_case_id: ${id}, recruiter_name: "Invented" }) { id } }`;
const DELETE_PARTS = (id) => ({
  "the case": `mutation { delete_saved_case(where: { id: { _eq: ${id} } }) { affected_rows } }`,
  "its facts": `mutation { delete_case_fact(where: { saved_case_id: { _eq: ${id} } }) { affected_rows } }`,
  "its share": `mutation { delete_case_share(where: { saved_case_id: { _eq: ${id} } }) { affected_rows } }`,
});
// The columns added for the fee amount and the worked-out mark (#66).
const FEE_COLUMNS =
  "fee_status fee_change_direction promise_fee_status promise_fee_number promise_fee_number_max promise_fee_approx promise_fee_currency promise_worked_out contract_fee_status contract_fee_number contract_fee_number_max contract_fee_approx contract_fee_currency contract_worked_out";
const ALL_FACTS = `id saved_case_id fact promise_number contract_number ${FEE_COLUMNS}`;
// Amounts no other row holds, so finding one in a reply means it was read.
const PROMISE_FEE = 65417;
const CONTRACT_FEE = 71923;
const FEE_ROW = (id) => `{ saved_case_id: ${id}, fact: recruitment_fees_paid_by, status: changed, fee_status: changed,
  fee_change_direction: worse, promise_status: read, promise_fee_status: read, promise_fee_number: ${PROMISE_FEE},
  promise_fee_number_max: ${PROMISE_FEE + 1000}, promise_fee_approx: false, promise_fee_currency: INR,
  promise_worked_out: false, contract_status: read, contract_fee_status: read, contract_fee_number: ${CONTRACT_FEE},
  contract_fee_approx: true, contract_fee_currency: INR, contract_worked_out: false }`;
const INSERT_FEE = (id) => `mutation { insert_case_fact(objects: [${FEE_ROW(id)}]) { affected_rows } }`;
// Inserts that turn into updates when the row is already there.
const UPSERTS = (id) => ({
  "a fact": `mutation { insert_case_fact(objects: [{ saved_case_id: ${id}, fact: basic_pay, status: same,
    promise_status: read, contract_status: read }],
    on_conflict: { constraint: case_fact_one_per_fact, update_columns: [status] }) { affected_rows } }`,
  "a fee amount": `mutation { insert_case_fact(objects: [${FEE_ROW(id)}], on_conflict: { constraint: case_fact_one_per_fact,
    update_columns: [contract_fee_number, contract_worked_out, fee_status] }) { affected_rows } }`,
  "the share": `mutation { insert_case_share_one(object: { saved_case_id: ${id}, recruiter_name: "Other" },
    on_conflict: { constraint: case_share_saved_case_id_key, update_columns: [recruiter_name] }) { id } }`,
});

/** Replaces the fee row the client saved with one that fills every new column. A worker may do both. */
async function addFee(who, id) {
  const reply = await gql(who.token, `mutation {
    delete_case_fact(where: { saved_case_id: { _eq: ${id} }, fact: { _eq: recruitment_fees_paid_by } }) { affected_rows }
    insert_case_fact(objects: [${FEE_ROW(id)}]) { affected_rows }
  }`);
  note(reply.body.data?.insert_case_fact?.affected_rows === 1, who.label, "setup", "(allowed) save the new columns", evidence(reply));
}

const holdsFee = (text) => text.includes(String(PROMISE_FEE)) || text.includes(String(CONTRACT_FEE));

/** The new columns, for someone who must see none of another person's amounts. */
async function noFees(who, token, id) {
  await refused(who, "read the new columns", token,
    `{ case_fact(where: { saved_case_id: { _eq: ${id} } }) { ${FEE_COLUMNS} } }`);
  await refused(who, "find a case by its fee amount", token,
    `{ case_fact(where: { saved_case_id: { _eq: ${id} }, contract_fee_number: { _eq: ${CONTRACT_FEE} } }) { saved_case_id } }`);
  await refused(who, "read the largest fee by aggregate", token,
    `{ case_fact_aggregate(where: { saved_case_id: { _eq: ${id} } }) { aggregate { max { contract_fee_number } } } }`);
  await refused(who, "change a fee amount", token,
    `mutation { update_case_fact(where: { saved_case_id: { _eq: ${id} } }, _set: { contract_fee_number: 1 }) { affected_rows } }`);
  await refused(who, "add a fee row", token, INSERT_FEE(id));
  const through = await gql(token, `{ saved_case(where: { id: { _eq: ${id} } }) { facts { ${FEE_COLUMNS} } } }`);
  // A clear refusal, or a real answer that holds neither amount. An error or a timeout is neither.
  note(nothing(through) || (answered(through) && !holdsFee(JSON.stringify(through.body.data))),
    who, "raw", "read the fees through the case", evidence(through));
  const heard = [];
  const watched = await subscribe(token, `subscription { case_fact { saved_case_id contract_fee_number } }`, 5000, heard);
  note(withheld(heard, id), who, "subscription", "watch the fees", watched.slice(0, 160) || "nothing received");
}

async function newColumns(privateCase, sharedCase, otherShared) {
  const read = (id) => `{ case_fact(where: { saved_case_id: { _eq: ${id} }, fact: { _eq: recruitment_fees_paid_by } }) { ${FEE_COLUMNS} } }`;
  const intact = (reply) => {
    const row = reply.body.data?.case_fact?.[0];
    return !!row && Number(row.promise_fee_number) === PROMISE_FEE && Number(row.contract_fee_number) === CONTRACT_FEE &&
      row.contract_fee_approx === true && row.fee_status === "changed";
  };
  await noFees("signed-out", null, privateCase);
  await noFees("signed-out", null, sharedCase);
  await noFees("worker B", B.token, privateCase);
  await noFees("worker B", B.token, sharedCase);
  await noFees("support", S.token, privateCase);

  const own = await gql(A.token, read(privateCase));
  note(intact(own), "worker A", "raw", "(allowed) read back own fee columns", evidence(own));
  const shared = await gql(S.token, read(sharedCase));
  note(intact(shared), "support", "raw", "(allowed) read the fees of a shared case", evidence(shared));
  const others = await gql(B.token, read(otherShared));
  note(intact(others), "worker B", "raw", "(allowed) read own fees", evidence(others));
  await refused("support", "change a shared fee amount", S.token,
    `mutation { update_case_fact(where: { saved_case_id: { _eq: ${sharedCase} } }, _set: { contract_fee_number: 1 }) { affected_rows } }`);
  await refused("support", "add a fee row to a shared case", S.token, INSERT_FEE(sharedCase));
}

async function signedOut(privateCase, sharedCase) {
  const who = "signed-out";
  const read = {
    "read cases": "{ saved_case { id country owner_account_id handling_status } }",
    "read one case by id": `{ saved_case_by_pk(id: ${sharedCase}) { id country } }`,
    "read facts": `{ case_fact { ${ALL_FACTS} } }`,
    "read shares and recruiters": "{ case_share { id saved_case_id recruiter_name recruiter_licence } }",
    "read accounts": "{ account { id username } }",
    "read roles": "{ fz_permission_role { id name } }",
    "read who has which role": "{ fz_account_has_permission_role { id account_id role_id } }",
    "count cases by aggregate": "{ saved_case_aggregate { aggregate { count } } }",
    "count shares by aggregate": "{ case_share_aggregate { aggregate { count } } }",
  };
  for (const [what, query] of Object.entries(read)) await refused(who, what, null, query);
  const real = await gql(null, `{ saved_case_by_pk(id: ${sharedCase}) { id } }`);
  const unreal = await gql(null, "{ saved_case_by_pk(id: 999999999) { id } }");
  if (JSON.stringify(real.body.data) !== JSON.stringify(unreal.body.data)) {
    gap(who, "can tell whether a case number exists (no contents)", `${evidence(real)} / ${evidence(unreal)}`.slice(0, 260));
  }
  const write = {
    "save a case for worker A": INSERT_CASE(A.id),
    "add a fact": INSERT_FACT(privateCase),
    "share a case": INSERT_SHARE(privateCase),
    "change a status": `mutation { update_saved_case(where: { id: { _eq: ${sharedCase} } }, _set: { handling_status: closed }) { affected_rows } }`,
    "give a role": `mutation { insert_fz_account_has_permission_role_one(object: { account_id: ${A.id}, role_id: ${supportRoleId} }) { id } }`,
    "delete an account": `mutation { deregisterByAccountId(ids: [${A.id}]) }`,
  };
  for (const [what, query] of Object.entries(write)) await refused(who, what, null, query);
  for (const [what, query] of Object.entries(DELETE_PARTS(sharedCase))) await refused(who, `delete ${what}`, null, query);
  for (const [label, id] of [["unshared", privateCase], ["shared", sharedCase]]) {
    for (const [what, query] of Object.entries(UPSERTS(id))) {
      await refused(who, `overwrite ${what} of A's ${label} case by upsert`, null, query);
    }
  }
  await refused(who, "forge a login as worker A", null,
    `{ loginWithLivePreviewUser(mockAccountId: ${A.id}, permissionRoles: ["support_group"]) { jwt { token } } }`);
  const nobody = actor("nobody");
  await rejects(who, "list cases", () => nobody.api.listMine());
  await rejects(who, "open a case", () => nobody.api.getCase(sharedCase));
  await rejects(who, "save a case", () => nobody.api.saveCase(result, "SA"));
  await rejects(who, "list shared cases", () => nobody.api.listShared());
  for (const table of ["saved_case", "case_fact", "case_share", "account"]) {
    const got = await subscribe(null, `subscription { ${table} { id } }`);
    note(got.includes("TABLE_ACCESS") && !/"data":\{"\w+":\[\{/.test(got), who, "subscription", `watch ${table}`, got.slice(0, 160));
  }
  await refused(who, "give a role through the account filter", null,
    `mutation { insert_account_has_permission_role_with_account_filter(where: { id: { _eq: ${A.id} } }, uuid: "${supportRoleUuid}") }`);
  await refused(who, "remove a role through the account filter", null,
    `mutation { delete_account_has_permission_role_by_account_filter(where: { id: { _eq: ${S.id} } }, uuid: "${supportRoleUuid}") }`);
}

async function otherWorker(privateCase, sharedCase, ownCase) {
  const who = "worker B";
  const { token } = B;
  for (const [label, id] of [["unshared", privateCase], ["shared", sharedCase]]) {
    await refused(who, `read A's ${label} case`, token, `{ saved_case(where: { id: { _eq: ${id} } }) { id country owner_account_id } }`);
    await refused(who, `read A's ${label} case by id`, token, `{ saved_case_by_pk(id: ${id}) { id country } }`);
    await refused(who, `read A's ${label} facts`, token, `{ case_fact(where: { saved_case_id: { _eq: ${id} } }) { ${ALL_FACTS} } }`);
    await refused(who, `read A's ${label} share and recruiter`, token,
      `{ case_share(where: { saved_case_id: { _eq: ${id} } }) { id recruiter_name recruiter_licence } }`);
    await refused(who, `change A's ${label} status`, token,
      `mutation { update_saved_case(where: { id: { _eq: ${id} } }, _set: { handling_status: closed }) { affected_rows } }`);
    await refused(who, `change the owner of A's ${label} case`, token,
      `mutation { update_saved_case(where: { id: { _eq: ${id} } }, _set: { owner_account_id: ${B.id} }) { affected_rows } }`);
    await refused(who, `add a fact to A's ${label} case`, token, INSERT_FACT(id));
    await refused(who, `attach a share to A's ${label} case`, token, INSERT_SHARE(id));
    for (const [what, query] of Object.entries(DELETE_PARTS(id))) await refused(who, `delete ${what} (A's ${label})`, token, query);
    for (const [what, query] of Object.entries(UPSERTS(id))) await refused(who, `overwrite ${what} of A's ${label} case by upsert`, token, query);
    await refused(who, `save own case with A's ${label} case as its share`, token,
      INSERT_CASE(B.id, `, share: { data: { saved_case_id: ${id} } }`));
    await returns(who, `open A's ${label} case`, () => B.api.getCase(id), (value) => value === null);
    await returns(who, `delete A's ${label} case`, () => B.api.deleteCase(id), (value) => value === false);
    await rejects(who, `set A's ${label} status`, () => B.api.setStatus(id, "closed"));
  }
  await refused(who, "list A's cases by owner", token, `{ saved_case(where: { owner_account_id: { _eq: ${A.id} } }) { id } }`);
  await refused(who, "count A's cases", token,
    `{ saved_case_aggregate(where: { owner_account_id: { _eq: ${A.id} } }) { aggregate { count } } }`);
  await refused(who, "save a case in A's name", token, INSERT_CASE(A.id));
  await refused(who, "save a case with no owner", token, INSERT_CASE(null));
  await refused(who, "find A's shares through a relation filter", token,
    `{ case_share(where: { saved_case: { owner_account_id: { _eq: ${A.id} } } }) { id saved_case_id } }`);
  const columns = await gql(token, "{ case_share { id recruiter_name recruiter_licence } }");
  note(answered(columns) && !columns.text.toLowerCase().includes(run), who, "raw", "read recruiter columns", evidence(columns));
  await rejects(who, "share A's case", () => B.api.setSharing(privateCase, { shared: true, recruiter: { name: "Invented" } }));
  await B.api.setSharing(sharedCase, { shared: false }).catch(() => undefined);
  await returns(who, "turn A's sharing off (A's case stays shared)", () => A.api.getCase(sharedCase), (value) => !!value?.sharedAt);
  await returns(who, "my list holds only my case", () => B.api.listMine(), (list) => list.every((c) => c.id === ownCase));
  await rejects(who, "list shared cases", () => B.api.listShared());
  await rejects(who, "look up recruiter matches", () => B.api.recruiterMatches(sharedCase));
  // B must get an answer holding B's own row, so silence does not count as a refusal.
  const watched = await subscribe(token, "subscription { saved_case { id } }");
  const sees = (id) => watched.includes(`"id":${id}}`);
  note(sees(ownCase) && !sees(privateCase) && !sees(sharedCase),
    who, "subscription", "watch cases: only my own", watched.slice(0, 160));
  const shares = await subscribe(token, "subscription { case_share { saved_case_id } }");
  note(shares.includes(`"saved_case_id":${ownCase}}`) && !shares.includes(`"saved_case_id":${sharedCase}}`),
    who, "subscription", "watch shares: only my own", shares.slice(0, 160));
  const facts = await subscribe(token, "subscription { case_fact { saved_case_id } }");
  note(facts.includes(`"saved_case_id":${ownCase}}`) && ![privateCase, sharedCase].some((id) => facts.includes(`"saved_case_id":${id}}`)),
    who, "subscription", "watch facts: only my own", facts.slice(0, 160));
  const real = await gql(token, `{ saved_case_by_pk(id: ${privateCase}) { id } }`);
  const unreal = await gql(token, "{ saved_case_by_pk(id: 999999999) { id } }");
  if (JSON.stringify(real.body.data) !== JSON.stringify(unreal.body.data)) {
    gap(who, "can tell whether a case number exists (no contents)", `${evidence(real)} / ${evidence(unreal)}`.slice(0, 260));
  }
}

async function ownCase(privateCase, sharedCase) {
  const who = "worker A";
  const { token } = A;
  await refused(who, "set own case status", token,
    `mutation { update_saved_case(where: { id: { _eq: ${sharedCase} } }, _set: { handling_status: closed }) { affected_rows } }`);
  await rejects(who, "set own case status", () => A.api.setStatus(sharedCase, "closed"));
  await refused(who, "save a case already closed", token, INSERT_CASE(A.id, ", handling_status: closed"));
  await refused(who, "hand own case to B", token,
    `mutation { update_saved_case(where: { id: { _eq: ${privateCase} } }, _set: { owner_account_id: ${B.id} }) { affected_rows } }`);
  await refused(who, "save a case owned by B", token, INSERT_CASE(B.id));
  for (const [field, value] of [["changed_count", 12], ["warning_count", -1]]) {
    await refused(who, `save ${field} = ${value}`, token,
      INSERT_CASE(A.id).replace(`${field}: 0`, `${field}: ${value}`));
  }
  await absent(who, "choose the date of a case", token, INSERT_CASE(A.id, ', created_at: "2000-01-01T00:00:00Z"'), "created_at");
  await absent(who, "choose the time of consent", token,
    `mutation { insert_case_share_one(object: { saved_case_id: ${privateCase}, created_at: "2000-01-01T00:00:00Z" }) { id } }`,
    "created_at");
  for (const column of ["id: 1", 'updated_at: "2000-01-01T00:00:00Z"']) {
    const name = column.split(":")[0];
    await absent(who, `choose the ${name} of a fact`, token, `mutation { insert_case_fact(objects: [{ saved_case_id: ${privateCase},
      ${column}, fact: total_pay, status: same, promise_status: read, contract_status: read }]) { affected_rows } }`, `'${name}'`);
    await absent(who, `choose the ${name} of a share`, token,
      `mutation { insert_case_share_one(object: { saved_case_id: ${privateCase}, ${column} }) { id } }`, `'${name}'`);
  }
  await refused(who, "add a fact to no case", token, `mutation { insert_case_fact(objects: [{ fact: total_pay, status: same,
    promise_status: read, contract_status: read }]) { affected_rows } }`);
  await refused(who, "share no case", token, 'mutation { insert_case_share_one(object: { recruiter_name: "Invented" }) { id } }');
  await refused(who, "read own account number column", token, "{ saved_case { owner_account_id } }");
  await refused(who, "change a saved fact", token,
    `mutation { update_case_fact(where: { saved_case_id: { _eq: ${privateCase} } }, _set: { contract_number: 1 }) { affected_rows } }`);
  await refused(who, "change shared recruiter in place", token,
    `mutation { update_case_share(where: { saved_case_id: { _eq: ${sharedCase} } }, _set: { recruiter_name: "Other" }) { affected_rows } }`);
  const columns = await gql(token, "{ case_share { id recruiter_name recruiter_licence } }");
  note(answered(columns) && !columns.text.toLowerCase().includes(run), who, "raw", "read back own recruiter columns", evidence(columns));
  await refused(who, "delete a case but leave its facts and share", token, DELETE_PARTS(sharedCase)["the case"]);
}

/**
 * Momen does not ask for update permission when an insert collides. It only reaches rows the
 * worker may insert, which they may also delete and insert again, so it is reported, not failed.
 */
async function ownUpsert() {
  const id = await A.api.saveCase(result, "AE");
  await A.api.setSharing(id, { shared: true, recruiter: { name: "Invented" } });
  for (const [what, query] of Object.entries(UPSERTS(id))) {
    const reply = await gql(A.token, query);
    if (!nothing(reply)) gap("worker A", `can overwrite ${what} of their own case by upsert (update is otherwise denied)`, evidence(reply));
  }
  await A.api.deleteCase(id);
}

async function selfGrant(sharedCase) {
  for (const who of [B, S]) {
    const name = who === B ? "worker B" : "support";
    const target = who === B ? B.id : A.id;
    await refused(name, who === B ? "give myself the support role" : "give worker A the support role", who.token,
      `mutation { insert_fz_account_has_permission_role_one(object: { account_id: ${target}, role_id: ${supportRoleId} }) { id } }`);
    await refused(name, "give a role through the account filter", who.token,
      `mutation { insert_account_has_permission_role_with_account_filter(where: { id: { _eq: ${target} } }, uuid: "${supportRoleUuid}") }`);
    await refused(name, "remove roles through the account filter", who.token,
      `mutation { delete_account_has_permission_role_by_account_filter(where: { id: { _eq: ${S.id} } }, uuid: "${supportRoleUuid}") }`);
    await refused(name, "read roles", who.token, "{ fz_permission_role { id name } }");
    await refused(name, "read who has which role", who.token, "{ fz_account_has_permission_role { id account_id role_id } }");
  }
  const rows = admin("{ fz_account_has_permission_role { account_id role_id } }").fz_account_has_permission_role;
  note(rows.length === 1 && rows[0].account_id === S.id,
    "admin", "verify", "only the admin's grant exists", JSON.stringify(rows));
  await rejects("worker B", "open the shared case after trying", () => B.api.listShared());
}

async function accountData() {
  for (const who of [B, S]) {
    const name = who === B ? "worker B" : "support";
    await refused(name, "read accounts", who.token, "{ account { id username } }");
    await refused(name, "read A's account by id", who.token, `{ account_by_pk(id: ${A.id}) { id username } }`);
    await refused(name, "read passwords, emails, phones", who.token,
      `{ account(where: { id: { _eq: ${A.id} } }) { password fz_email fz_phone_number } }`);
    await refused(name, "count accounts", who.token, "{ account_aggregate { aggregate { count } } }");
    await refused(name, "probe accounts through role filters", who.token,
      "{ account(where: { roles: { role: { users: { user: { username: { _is_null: false } } } } } }) { id } }");
    await absent(name, "filter cases by owner account (there is no such link)", who.token,
      "{ saved_case(where: { owner: { username: { _is_null: false } } }) { id } }", "owner");
    await refused(name, "rename A", who.token,
      `mutation { update_account_by_pk(pk_columns: { id: ${A.id} }, _set: { username: "taken-${run}" }) { id } }`);
    await refused(name, "delete A's account", who.token, `mutation { deregisterByAccountId(ids: [${A.id}]) }`);
    await refused(name, "forge a login as A", who.token,
      `{ loginWithLivePreviewUser(mockAccountId: ${A.id}, permissionRoles: ["support_group"]) { jwt { token } } }`);
  }
  const again = actor("again");
  await returns("admin", "A can still sign in", () => again.api.signIn(A.username, A.password), (s) => s.accountId === A.id);
}

async function supportBeforeAndAfter(privateCase, sharedCase, otherShared) {
  const who = "support";
  const { token } = S;
  await refused(who, "read an unshared case", token, `{ saved_case(where: { id: { _eq: ${privateCase} } }) { id country } }`);
  await refused(who, "read an unshared case by id", token, `{ saved_case_by_pk(id: ${privateCase}) { id country } }`);
  await refused(who, "read unshared facts", token, `{ case_fact(where: { saved_case_id: { _eq: ${privateCase} } }) { ${ALL_FACTS} } }`);
  await refused(who, "reach an unshared case through a relation filter", token,
    `{ case_share(where: { saved_case: { id: { _eq: ${privateCase} } } }) { id } }`);
  await refused(who, "change an unshared status", token,
    `mutation { update_saved_case(where: { id: { _eq: ${privateCase} } }, _set: { handling_status: closed }) { affected_rows } }`);
  await returns(who, "open an unshared case", () => S.api.getCase(privateCase), (value) => value === null);
  await returns(who, "set an unshared status", () => S.api.setStatus(privateCase, "closed"), (value) => value === false);

  // What support is meant to do, so the refusals above are not just a broken role.
  await returns(who, "(allowed) list shared cases", () => S.api.listShared(),
    (list) => list.some((c) => c.id === sharedCase && c.recruiter.name === RECRUITER) && !list.some((c) => c.id === privateCase));
  await returns(who, "(allowed) open a shared case", () => S.api.getCase(sharedCase), (c) => c?.facts.length === result.facts.length);
  await returns(who, "(allowed) set its status", () => S.api.setStatus(sharedCase, "in_progress"), (value) => value === true);
  await returns("worker A", "(allowed) see the new status", () => A.api.getCase(sharedCase), (c) => c?.status === "in_progress");
  await returns(who, "(allowed) possible recruiter match", () => S.api.recruiterMatches(sharedCase),
    (list) => list.some((m) => m.caseId === otherShared && m.certainty === "possible match"));

  await refused(who, "read whose a shared case is", token, `{ saved_case(where: { id: { _eq: ${sharedCase} } }) { owner_account_id } }`);
  const sharedFacts = await subscribe(token, "subscription { case_fact { saved_case_id } }");
  note(sharedFacts.includes(`"saved_case_id":${sharedCase}}`) && !sharedFacts.includes(`"saved_case_id":${privateCase}}`),
    who, "subscription", "watch facts: shared ones only", sharedFacts.slice(0, 160));
  const before = await subscribe(token, "subscription { case_share { saved_case_id } }");
  note(before.includes(`"saved_case_id":${sharedCase}}`) && !before.includes(`"saved_case_id":${privateCase}}`),
    who, "subscription", "watch shares: shared ones only", before.slice(0, 160));

  for (const set of ["country: OM", "invented: false", "changed_count: 0", `owner_account_id: ${S.id}`]) {
    await refused(who, `change a shared case's ${set.split(":")[0]}`, token,
      `mutation { update_saved_case(where: { id: { _eq: ${sharedCase} } }, _set: { ${set} }) { affected_rows } }`);
  }
  await refused(who, "change shared recruiter details", token,
    `mutation { update_case_share(where: { saved_case_id: { _eq: ${sharedCase} } }, _set: { recruiter_name: "Other" }) { affected_rows } }`);
  await refused(who, "change a shared fact", token,
    `mutation { update_case_fact(where: { saved_case_id: { _eq: ${sharedCase} } }, _set: { contract_number: 1 }) { affected_rows } }`);
  await refused(who, "add a fact to a shared case", token, INSERT_FACT(sharedCase));
  await refused(who, "share a worker's case for them", token, INSERT_SHARE(privateCase));
  await refused(who, "save a case in A's name", token, INSERT_CASE(A.id));
  for (const [what, query] of Object.entries(DELETE_PARTS(sharedCase))) await refused(who, `delete ${what} of a shared case`, token, query);
  for (const [what, query] of Object.entries(UPSERTS(sharedCase))) await refused(who, `overwrite ${what} of a shared case by upsert`, token, query);
  await returns(who, "delete a worker's shared case", () => S.api.deleteCase(sharedCase), (value) => value === false);
  await returns("worker A", "case is intact afterwards", () => A.api.getCase(sharedCase),
    (c) => !!c?.sharedAt && c.facts.length === result.facts.length);
  const fees = await gql(A.token, `{ case_fact(where: { saved_case_id: { _eq: ${sharedCase} } }) { ${FEE_COLUMNS} } }`);
  note(holdsFee(fees.text), "worker A", "raw", "the fee amounts are intact afterwards", evidence(fees));
}

async function sharingOff(sharedCase) {
  const who = "support";
  const { token } = S;
  await A.api.setSharing(sharedCase, { shared: false });
  await refused(who, "read the case after sharing is off", token, `{ saved_case(where: { id: { _eq: ${sharedCase} } }) { id } }`);
  await refused(who, "read its facts after sharing is off", token,
    `{ case_fact(where: { saved_case_id: { _eq: ${sharedCase} } }) { ${ALL_FACTS} } }`);
  await refused(who, "read the recruiter table for it after sharing is off", token,
    `{ case_share(where: { saved_case_id: { _eq: ${sharedCase} } }) { recruiter_name recruiter_licence } }`);
  const all = await gql(token, "{ case_share { saved_case_id recruiter_name recruiter_licence } }");
  note(answered(all) && !!all.body.data.case_share?.some((row) => row.recruiter_licence === LICENCE_B) && !all.text.includes(LICENCE_A),
    who, "raw", "find the deleted licence anywhere", evidence(all));
  await refused(who, "change status after sharing is off", token,
    `mutation { update_saved_case(where: { id: { _eq: ${sharedCase} } }, _set: { handling_status: closed }) { affected_rows } }`);
  for (const [table, key] of [["case_share", "saved_case_id"], ["case_fact", "saved_case_id"], ["saved_case", "id"]]) {
    const got = await subscribe(token, `subscription { ${table} { ${key} } }`);
    note(got.includes('"next"') && !got.includes('"errors"') && !new RegExp(`"${key}":${sharedCase}[,}]`).test(got),
      who, "subscription", `watch ${table} after sharing is off`, got.slice(0, 160));
  }
  await returns(who, "open it after sharing is off", () => S.api.getCase(sharedCase), (value) => value === null);
  await returns(who, "match it after sharing is off", () => S.api.recruiterMatches(sharedCase), (list) => list.length === 0);
  const left = admin(`{ case_share(where: { saved_case_id: { _eq: ${sharedCase} } }) { id } }`).case_share;
  note(left.length === 0, "admin", "verify", "recruiter row is deleted, not hidden", JSON.stringify(left));
}

async function upload(token, content) {
  const md5 = createHash("md5").update(content).digest("base64");
  const reply = await gql(token, `query ($m: String!) { filePresignedUrlV2(md5Base64: $m, format: CSV, name: "check.csv", suffix: "csv") {
    fileId uploadUrl uploadHeaders } }`, { m: md5 });
  const file = reply.body.data?.filePresignedUrlV2;
  if (!file) return null;
  const sent = await fetch(file.uploadUrl, { method: "PUT", headers: file.uploadHeaders, body: content });
  if (!sent.ok) throw new Error(`upload failed with HTTP ${sent.status}`);
  return file.fileId;
}

/** Waits for an import to end, so that a late write cannot slip past the row count. */
async function finished(token, taskId) {
  let status = "none";
  for (let tries = 0; taskId && tries < 30; tries += 1) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    const reply = await gql(token, `{ findImportTaskById(importTaskId: ${taskId}) { status } }`);
    status = reply.body.data?.findImportTaskById?.status ?? "unreadable";
    if (!/PROGRESS|PENDING|CREATED|QUEUED|unreadable/.test(status)) return { done: true, status };
  }
  return { done: !taskId, status };
}

async function importAndGaps() {
  const fileId = await upload(B.token, `account_id,role_id\n${B.id},${supportRoleId}\n`);
  if (fileId === null) note(true, "worker B", "raw", "upload a CSV to import", "upload refused");
  else {
    const query = `mutation ($f: Long!) { importFromCsvFile(mappings: [{ fileId: $f, tableName: "fz_account_has_permission_role", update: false }]) { id status } }`;
    await refused("signed-out", "import a CSV into the role table", null, query, { f: fileId });
    const reply = await gql(B.token, query, { f: fileId });
    const task = await finished(B.token, reply.body.data?.importFromCsvFile?.id);
    const rows = admin(`{ fz_account_has_permission_role(where: { account_id: { _eq: ${B.id} } }) { id } }`).fz_account_has_permission_role;
    note(task.done && rows.length === 0, "worker B", "raw", "import a CSV to give myself the support role",
      `${rows.length} roles written; task ${task.status}; ${evidence(reply)}`);
    if (reply.body.data?.importFromCsvFile) gap("worker B", "importFromCsvFile accepts a signed-in user (the task wrote nothing)", evidence(reply));
    gap("worker B", `left an uploaded file, id ${fileId}`, "Momen gives users no way to delete it");
  }
  // The same import into a table users may insert into, but in another worker's name.
  const forged = await upload(B.token,
    `owner_account_id,country,contract_language,changed_count,warning_count,invented\n${A.id},KW,ar,0,0,true\n`);
  if (forged !== null) {
    const count = () => admin(`{ saved_case(where: { owner_account_id: { _eq: ${A.id} } }) { id } }`).saved_case.length;
    const before = count();
    const reply = await gql(B.token, `mutation ($f: Long!) { importFromCsvFile(mappings: [{ fileId: $f, tableName: "saved_case",
      update: false }]) { id status } }`, { f: forged });
    const task = await finished(B.token, reply.body.data?.importFromCsvFile?.id);
    const after = count();
    note(task.done && after === before, "worker B", "raw", "import a CSV case in A's name",
      `${after - before} cases written; task ${task.status}; ${evidence(reply)}`);
    gap("worker B", `left an uploaded file, id ${forged}`, "Momen gives users no way to delete it");
  }
  for (const table of ["saved_case", "case_share", "account"]) {
    const reply = await gql(null, `{ getTableCount(tableName: "${table}") { value } }`);
    if (!nothing(reply)) gap("signed-out", `can count rows of ${table} (number only, no contents)`, evidence(reply));
  }
  const file = await gql(null, `{ filePresignedUrlV2(md5Base64: "1B2M2Y8AsgTpgAmY7PhCfg==", format: CSV, name: "x.csv", suffix: "csv") { fileId } }`);
  if (!nothing(file)) gap("signed-out", "can ask for a file upload address", evidence(file));
  const image = await gql(null, `{ imagePresignedUrlV2(imgMd5Base64: "1B2M2Y8AsgTpgAmY7PhCfg==", imageSuffix: PNG) { imageId } }`);
  if (!nothing(image)) gap("signed-out", "can ask for an image upload address", evidence(image));
  const condition = await gql(B.token, `{ fz_testCondition(context: {}, content: { language: "MVEL", content: "1 == 1" }) }`);
  if (condition.status !== 401 && condition.status !== 403) {
    gap("worker B", "fz_testCondition is reachable when signed in (not probed further)", evidence(condition));
  }
}

async function cleanUp() {
  for (const who of [A, B]) {
    if (!who.api.session()) continue;
    for (const item of await who.api.listMine()) await who.api.deleteCase(item.id);
  }
  if (S.api.session()) admin(`mutation { delete_fz_account_has_permission_role(where: { account_id: { _eq: ${S.id} } }) { affected_rows } }`);
  const ids = [];
  for (const who of [A, B, S]) {
    if (!who.api.session()) continue;
    ids.push(who.id);
    const reply = await gql(who.token, "mutation ($p: String!) { deregisterByPassword(password: $p) }", { p: who.password });
    console.log(`cleanup: deregister ${who.label}: ${evidence(reply)}`);
  }
  const left = admin(`{ saved_case { id } case_fact { id } case_share { id }
    fz_account_has_permission_role { account_id role_id } account { id username } }`);
  lines.push(`LEFT | invented accounts of this run (emptied, ids remain): ${ids.join(", ")}`);
  lines.push(`LEFT | tables after cleanup: ${JSON.stringify(left)}`);
  console.log(lines.slice(-2).join("\n"));
}

try {
  for (const who of [A, B, S]) await who.api.signUp(who.username, who.password);
  const [role] = admin('{ fz_permission_role(where: { name: { _eq: "support_group" } }) { id uuid } }').fz_permission_role;
  supportRoleId = role.id;
  supportRoleUuid = role.uuid;
  admin(`mutation { insert_fz_account_has_permission_role_one(object: { account_id: ${S.id}, role_id: ${supportRoleId} }) { id } }`);
  note((await S.api.signIn(S.username, S.password)).isSupport, "admin", "setup", "support role given by the admin", "isSupport");
  note(!A.api.session().isSupport && !B.api.session().isSupport, "admin", "setup", "workers are not support", "isSupport false");

  const privateCase = await A.api.saveCase(result, "SA");
  const sharedCase = await A.api.saveCase(result, "QA");
  const otherShared = await B.api.saveCase(result, "KW");
  await A.api.setSharing(sharedCase, { shared: true, recruiter: { name: RECRUITER, licence: LICENCE_A } });
  await B.api.setSharing(otherShared, { shared: true, recruiter: { name: RECRUITER.toUpperCase(), licence: LICENCE_B } });

  await addFee(A, privateCase);
  await addFee(A, sharedCase);
  await addFee(B, otherShared);

  await newColumns(privateCase, sharedCase, otherShared);
  await signedOut(privateCase, sharedCase);
  await otherWorker(privateCase, sharedCase, otherShared);
  await ownCase(privateCase, sharedCase);
  await ownUpsert();
  await selfGrant(sharedCase);
  await accountData();
  await supportBeforeAndAfter(privateCase, sharedCase, otherShared);
  await sharingOff(sharedCase);
  await importAndGaps();
  await returns("worker A", "(allowed) delete own case", () => A.api.deleteCase(privateCase), (value) => value === true);
} finally {
  await cleanUp();
  const passed = lines.filter((line) => line.startsWith("PASS")).length;
  console.log(`\n${passed} passed, ${failed} failed, ${gaps.length} platform gaps noted`);
  if (failed) process.exitCode = 1;
}
