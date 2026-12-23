// Offline: npm run test:momen. Invented replies, including the ones that must not pass as a refusal.
import assert from "node:assert/strict";
import { test } from "node:test";

import { answered, nothing, withheld } from "./momen-access-rules.mjs";

const refusal = { extensions: { classification: "TABLE_ACCESS" }, message: "no" };
const crash = { extensions: { classification: "INTERNAL_ERROR" }, message: "boom" };
const reply = (body, status = 200) => ({ status, body });
const next = (data, errors) => ({ type: "next", payload: { data, ...(errors ? { errors } : {}) } });

test("a refusal or an empty answer is nothing; rows, crashes and empty replies are not", () => {
  assert.equal(nothing(reply({}, 401)), true);
  assert.equal(nothing(reply({ errors: [refusal] })), true);
  assert.equal(nothing(reply({ data: { saved_case: [] } })), true);
  assert.equal(nothing(reply({})), false);
  assert.equal(nothing(reply({ data: {} })), false);
  assert.equal(nothing(reply({ errors: [crash] })), false);
  assert.equal(nothing(reply({}, 500)), false);
  assert.equal(answered(reply({ data: { saved_case: [] } })), true);
  assert.equal(answered(reply({}, 500)), false);
});

test("a leaked fee row fails through the case, whatever amount it holds", () => {
  for (const amount of [1, 987654, null]) {
    const leaked = reply({ data: { saved_case: [{ facts: [{ contract_fee_number: amount }] }] } });
    assert.equal(nothing(leaked), false, String(amount));
  }
});

test("a watch passes only when every answer withholds this case", () => {
  assert.equal(withheld([next({ case_fact: [] })], 7), true);
  assert.equal(withheld([next({ case_fact: [{ saved_case_id: 8 }, { saved_case_id: "9" }] })], 7), true);
  assert.equal(withheld([{ type: "error", payload: [refusal] }], 7), true);
  assert.equal(withheld([next(null, [refusal])], 7), true);

  assert.equal(withheld([], 7), false);
  assert.equal(withheld([{ type: "complete" }], 7), false);
  assert.equal(withheld([next({ case_fact: [{ saved_case_id: 7 }] })], 7), false);
});

test("an error message with no error in it is not a refusal", () => {
  for (const payload of [[], undefined, null, [null], [crash], [refusal, crash]]) {
    assert.equal(withheld([{ type: "error", payload }], 7), false, JSON.stringify(payload));
  }
});

test("a row that does not say whose it is is not somebody else's", () => {
  for (const saved_case_id of [null, "", false, true, 0, -1, 1.5, "1e3", " 8", [8], undefined]) {
    assert.equal(withheld([next({ case_fact: [{ saved_case_id }] })], 7), false, JSON.stringify(saved_case_id));
  }
});

test("every answer is looked at, and data under another name is refused", () => {
  const leak = next({ case_fact: [{ saved_case_id: 7 }] });
  const clean = next({ case_fact: [] });
  assert.equal(withheld([leak, clean], 7), false);
  assert.equal(withheld([clean, leak], 7), false);
  assert.equal(withheld([next({ case_fact: [], fees: [{ contract_fee_number: 5 }] })], 7), false);
  assert.equal(withheld([next({ other: { contract_fee_number: 5 } }, [refusal])], 7), false);
});
