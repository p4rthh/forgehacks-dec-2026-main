// What counts as "Momen said no", for momen-access-check.mjs. Kept apart so it can be tested offline
// with invented replies (momen-access-rules.test.mjs). Anything unclear is not a refusal.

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
  !!error && (DENIALS.has(error.extensions?.classification) || /cannot be accessed|无访问权限/.test(error.message ?? ""));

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
export function nothing({ status, body }) {
  if (status === 401 || status === 403) return true;
  if (status !== 200) return false;
  const errors = body.errors ?? [];
  if (!errors.every(denial)) return false;
  if (!body.data) return errors.length > 0;
  return Object.keys(body.data).length > 0 && Object.values(body.data).every(empty);
}

/** A case number is a whole number above 0. Anything else does not say whose row it is. */
function otherCase(value, id) {
  const number = typeof value === "number" ? value : typeof value === "string" && /^\d+$/.test(value) ? Number(value) : NaN;
  return Number.isInteger(number) && number > 0 && number !== Number(id);
}

/** One message of a watch on `case_fact`: a refusal, or rows that are none of this case's. */
function held({ type, payload }, id) {
  if (type === "error") {
    const errors = [payload ?? []].flat();
    return errors.length > 0 && errors.every(denial);
  }
  const errors = [payload?.errors ?? []].flat();
  if (!errors.every(denial)) return false;
  const { case_fact: rows, ...other } = payload?.data ?? {};
  if (!Object.values(other).every(empty)) return false;
  if (!Array.isArray(rows)) return !rows && errors.length > 0;
  return rows.every((row) => otherCase(row?.saved_case_id, id));
}

/**
 * True when a watch on the fees answered, and every answer was a refusal or rows without this case.
 * Silence, a timeout or a socket error proves nothing.
 */
export function withheld(messages, id) {
  const answers = messages.filter(({ type }) => type === "next" || type === "error");
  return answers.length > 0 && answers.every((message) => held(message, id));
}

/** A real GraphQL answer, so that what is missing from it was withheld and not lost to a failure. */
export const answered = ({ status, body }) => status === 200 && !!body.data && (body.errors ?? []).every(denial);
