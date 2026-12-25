// Offline: Momen is never called. Run from web/: npm run test:momen
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import type { CheckResult, ComparedFact, Fact, FactName, FactValue } from "../api/types";
import { createMomenClient, MomenError } from "./client";
import type { SessionStore } from "./client";
import {
  cleanRecruiter,
  FACT_COLUMNS,
  INDICATOR_SOURCES,
  jobTitleCode,
  recruiterDraft,
  recruiterKey,
  restoreComparison,
  stripResult,
} from "./strip";

// Invented values that must never leave the device.
const SECRETS = ["P1234567", "+91 98765 43210", "Invented Person", "QUOTE-FROM-CONTRACT", "Invented Agency"];

function fact(name: FactName, value: FactValue, unit: string | null = null, extra: Partial<Fact> = {}): Fact {
  return {
    fact: name,
    status: "read",
    value,
    unit,
    page: 1,
    source_text: `QUOTE-FROM-CONTRACT ${SECRETS.join(" ")}`,
    reading_a: "P1234567",
    reading_b: "+91 98765 43210",
    ...extra,
  };
}

function row(promise: Fact, contract: Fact, more: Partial<ComparedFact> = {}): ComparedFact {
  return { fact: promise.fact, status: "changed", promise, contract, ...more };
}

function result(facts: ComparedFact[], warnings: CheckResult["warnings"] = []): CheckResult {
  const extra = {
    recruiter_facts: {
      recruiting_agent_name: {
        promise: { status: "not_stated", value: null },
        contract: { status: "read", value: "Invented Agency" },
      },
      recruiting_agent_license: {
        promise: { status: "read", value: "INV-001" },
        contract: { status: "not_stated", value: null },
      },
    },
    passport_number: "P1234567",
    workerName: "Invented Person",
  };
  return {
    id: "check-1",
    invented: true,
    documents: {
      promise: { language: "en", text: SECRETS.join("\n") },
      contract: { language: "ar", text: SECRETS.join("\n") },
    },
    facts,
    warnings,
    ...extra,
  };
}

function assertNoSecrets(value: unknown) {
  const text = JSON.stringify(value);
  for (const secret of SECRETS) assert.ok(!text.includes(secret), `leaked ${secret}: ${text}`);
}

test("only the allow-listed columns are produced, with no words from the documents", () => {
  const hostile: ComparedFact[] = [
    row(fact("basic_pay", 1200, "SAR/month"), fact("basic_pay", "Invented Person earns P1234567", "call +91 98765 43210")),
    row(fact("job_title", "AC Technician"), fact("job_title", "Invented Person")),
    row(fact("passport_kept_by_employer", "P1234567"), fact("passport_kept_by_employer", true)),
    row(fact("deductions_permitted", "QUOTE-FROM-CONTRACT"), fact("deductions_permitted", "Conditional")),
    row(fact("recruitment_fees_paid_by", "Invented Agency"), fact("recruitment_fees_paid_by", "job seeker.")),
    row(fact("recruiting_agent_name" as FactName, "Invented Agency"), fact("recruiting_agent_name" as FactName, "x")),
  ];
  const stripped = stripResult(result(hostile));
  assertNoSecrets(stripped);
  assert.equal(stripped.rows.length, 5);
  for (const saved of stripped.rows) assert.deepEqual(Object.keys(saved).sort(), [...FACT_COLUMNS].sort());
  const by = Object.fromEntries(stripped.rows.map((r) => [r.fact, r]));
  assert.equal(by.basic_pay.contract_number, null);
  assert.equal(by.basic_pay.contract_currency, null);
  assert.equal(by.job_title.promise_title, "air_conditioning_technician");
  assert.equal(by.job_title.contract_title, "other");
  assert.equal(by.passport_kept_by_employer.promise_flag, null);
  assert.equal(by.passport_kept_by_employer.contract_flag, true);
  assert.equal(by.deductions_permitted.contract_choice, "conditional");
  assert.equal(by.recruitment_fees_paid_by.contract_choice, "worker");
});

test("an unread side keeps no value", () => {
  const unread = fact("basic_pay", 900, "SAR/month", { status: "cannot_verify" });
  const [saved] = stripResult(result([row(fact("basic_pay", 1200, "SAR/month"), unread)])).rows;
  assert.equal(saved.contract_status, "cannot_verify");
  assert.equal(saved.contract_number, null);
});

function survivesSaving(demo: CheckResult) {
  const stripped = stripResult(demo);
  const text = JSON.stringify(stripped);
  for (const item of demo.facts) {
    for (const quote of [item.promise.source_text, item.contract.source_text]) {
      if (quote) assert.ok(!text.includes(quote));
    }
  }
  const fee = demo.recruiter_facts?.recruitment_fee_amount;
  for (const quote of [fee?.promise.source_text, fee?.contract.source_text]) assert.ok(!quote || !text.includes(quote));
  const restored = restoreComparison(stripped.rows);
  if (fee) {
    const kept = restored.recruiter_facts!;
    for (const side of ["promise", "contract"] as const) {
      const got = kept.recruitment_fee_amount[side];
      assert.deepEqual([got.status, got.value, got.unit], [fee[side].status, fee[side].value, fee[side].unit]);
    }
    assert.equal(kept.fee_comparison?.status, demo.recruiter_facts?.fee_comparison?.status);
  }
  assert.equal(restored.facts.length, demo.facts.length);
  assert.equal(stripped.changedCount, demo.facts.filter((f) => f.status === "changed").length);
  assert.deepEqual(
    restored.warnings.map((w) => [w.fact, w.indicator, w.source?.url]).sort(),
    demo.warnings.map((w) => [w.fact, w.indicator, w.source?.url]).sort(),
  );
  for (const item of restored.facts) {
    const original = demo.facts.find((f) => f.fact === item.fact)!;
    assert.equal(item.status, original.status);
    assert.equal(item.change_direction, original.change_direction);
    assert.deepEqual(item.currency_rounding, original.currency_rounding);
    if (item.fact === "basic_pay") assert.equal(item.contract.value, original.contract.value);
    assert.equal(item.contract.worked_out ?? false, original.contract.worked_out ?? false);
    assert.equal(item.promise.worked_out ?? false, original.promise.worked_out ?? false);
    assert.equal(item.contract.source_text, null);
    assert.equal(item.contract.page, null);
  }
}

test("a comparison with every kind of row survives saving and loading, without its quotes", () =>
  survivesSaving(JSON.parse(readFileSync("e2e/every-row.json", "utf8"))));

test("so does the example", () =>
  survivesSaving(JSON.parse(readFileSync("src/lib/api/demo-data.json", "utf8")).result));

const noQuote = { source_text: null, page: null, reading_a: null, reading_b: null };
const amount = (value: FactValue, unit: string | null = "INR") => ({ status: "read" as const, value, unit, ...noQuote });

function withFees(promise: ReturnType<typeof amount>, contract: ReturnType<typeof amount>): CheckResult {
  const payer = row(fact("recruitment_fees_paid_by", "employer"), fact("recruitment_fees_paid_by", "worker"));
  return {
    ...result([payer]),
    recruiter_facts: {
      recruitment_fee_amount: { promise, contract },
      fee_comparison: {
        status: "changed",
        change_direction: "worse",
        currency_rounding: { rate_date: "2026-12-01", allowance_percent: 2, change_percent: 30 },
      },
    },
  };
}

test("the fee amount survives saving: one number, a range or about, with how the two compare", () => {
  for (const [value, restored] of [
    [65000, 65000],
    [0, 0],
    ["20000-30000", "20000-30000"],
    ["20,000 to 30,000", "20000-30000"],
    ["approx 5000", "approx 5000"],
  ] as const) {
    const saved = restoreComparison(stripResult(withFees(amount(value), amount(70000))).rows);
    assert.equal(saved.recruiter_facts?.recruitment_fee_amount.promise.value, restored);
    assert.equal(saved.recruiter_facts?.recruitment_fee_amount.promise.unit, "INR");
    assert.equal(saved.recruiter_facts?.recruitment_fee_amount.contract.value, 70000);
    assert.deepEqual(saved.recruiter_facts?.fee_comparison, {
      status: "changed",
      change_direction: "worse",
      currency_rounding: { rate_date: "2026-12-01", allowance_percent: 2, change_percent: 30 },
    });
    // The rounding belongs to the amounts, not to who pays.
    assert.equal(saved.facts[0].currency_rounding, undefined);
  }
});

test("words are never saved as a fee amount or currency", () => {
  const stripped = stripResult(withFees(amount("Invented Person P1234567"), amount(1, "QUOTE-FROM-CONTRACT")));
  assertNoSecrets(stripped);
  const [saved] = stripped.rows;
  assert.equal(saved.promise_fee_status, "cannot_verify");
  assert.equal(saved.promise_fee_number, null);
  // Nothing to compare once one amount is lost.
  assert.equal(saved.fee_status, "cannot_verify");
  assert.equal(saved.fee_change_direction, null);
  // An unknown currency is dropped, and the amount with it.
  assert.equal(saved.contract_fee_status, "cannot_verify");
  assert.equal(saved.contract_fee_number, null);
  assert.equal(saved.contract_fee_currency, null);
});

test("an amount that cannot be held or priced is never saved as read", () => {
  const huge = "9".repeat(400);
  for (const [value, unit] of [
    [`${huge}-${huge}`, "INR"],
    [`1000 to ${huge}`, "INR"],
    [`approx ${huge}`, "INR"],
    ["30000-20000", "INR"],
    [65000, "ZZZ"],
    ["20000-30000", "rupees"],
  ] as const) {
    const [saved] = stripResult(withFees(amount(value, unit), amount(70000))).rows;
    const what = `${value} ${unit}`.slice(0, 40);
    assert.equal(saved.promise_fee_status, "cannot_verify", what);
    assert.equal(saved.promise_fee_number, null, what);
    assert.equal(saved.promise_fee_number_max, null, what);
    assert.equal(saved.fee_status, "cannot_verify", what);
    assert.equal(saved.fee_change_direction, null, what);
    assert.equal(saved.change_percent, null, what);
  }
  // No currency at all is not an unknown one: "no fees" names none.
  assert.equal(stripResult(withFees(amount(0, null), amount(70000))).rows[0].promise_fee_status, "read");
});

test("a row without its rounding fields gives no rounding, not NaN", () => {
  const [full] = stripResult(withFees(amount(1), amount(2))).rows;
  const bare = { ...full, rate_date: undefined, allowance_percent: undefined, change_percent: undefined };
  const restored = restoreComparison([bare as unknown as typeof full]);
  assert.equal(restored.recruiter_facts?.fee_comparison?.status, "changed");
  assert.equal(restored.recruiter_facts?.fee_comparison?.currency_rounding, undefined);
});

test("a case saved before fee amounts were kept has none, not an empty one", () => {
  const [full] = stripResult(withFees(amount(1), amount(2))).rows;
  const old = { ...full, fee_status: null, promise_fee_status: null, contract_fee_status: null };
  assert.equal("recruiter_facts" in restoreComparison([old]), false);
});

test("a total we added up stays marked as ours", () => {
  const total = fact("total_pay", 1500, "SAR/month", { worked_out: true });
  const saved = restoreComparison(stripResult(result([row(total, fact("total_pay", 1500, "SAR/month"))])).rows);
  assert.equal(saved.facts[0].promise.worked_out, true);
  assert.equal(saved.facts[0].contract.worked_out, undefined);
});

test("units keep their meaning", () => {
  const cases: [FactName, string, string | null][] = [
    ["days_off", "working days/week", "working days/week"],
    ["days_off", "days off per week", "days off/week"],
    ["days_off", "days/week", "days/week"],
    ["daily_hours", "h/day", "hours/day"],
    ["daily_hours", "hours per week", "hours/week"],
    ["contract_length_months", "months", "months"],
    ["probation_days", "days", "days"],
    ["basic_pay", "sar per month", "SAR/month"],
    ["basic_pay", "XYZ/month", null],
    ["daily_hours", "call 9876543210", null],
  ];
  for (const [name, unit, expected] of cases) {
    const { rows } = stripResult(result([row(fact(name, 6, unit), fact(name, 6, unit))]));
    assert.equal(restoreComparison(rows).facts[0].promise.unit, expected, unit);
  }
});

test("job titles are saved only as listed codes", () => {
  assert.equal(jobTitleCode("Air-Conditioning Technician."), "air_conditioning_technician");
  assert.equal(jobTitleCode("Housemaid"), "domestic_worker");
  assert.equal(jobTitleCode("Driver (Dammam)"), "other");
  assert.equal(jobTitleCode("سائق"), "other");
  assert.equal(jobTitleCode(12), null);
});

test("warning sources match engine/warnings.py", () => {
  const python = readFileSync("../engine/warnings.py", "utf8");
  for (const source of Object.values(INDICATOR_SOURCES)) {
    assert.ok(python.includes(`"${source.quote}"`), source.quote);
    assert.ok(python.includes(`section ${source.title.split("section ")[1]}"`), source.title);
    assert.ok(python.includes(`#page=${source.url.split("#page=")[1]}"`), source.url);
  }
});

test("recruiter details are offered for correction and cleaned before sending", () => {
  assert.deepEqual(recruiterDraft(result([])), { name: "Invented Agency", licence: "INV-001" });
  assert.deepEqual(recruiterDraft({}), { name: "", licence: "" });
  assert.deepEqual(cleanRecruiter({ name: "  Invented\n Agency ", licence: "B-0123/MUM/1000+/8888/2015" }), {
    name: "Invented Agency",
    licence: "B-0123/MUM/1000+/8888/2015",
  });
  assert.equal(cleanRecruiter({ name: "Agent +91 98765 43210" }).name, "");
  assert.equal(cleanRecruiter({ name: "Agent P1234567" }).name, "");
  for (const licence of [
    "P1234567",
    "Passport P1234567",
    "P1234567 / EXP 2030",
    "A12345678",
    "+91 98765 43210",
    "9876543210",
    "5512 3456",
    "call +974 5512 3456 today",
    "call +974/5512/3456",
    "tel 9876543210",
    "Mob 050 123 4567",
    "WA 0091 98765 43210",
    "AB1234567",
    "EA 12345678",
  ]) {
    assert.equal(cleanRecruiter({ licence }).licence, "", licence);
  }
  for (const name of [
    "Agent +\u0669\u0661 \u0669\u0668\u0667\u0666\u0665 \u0664\u0663\u0662\u0661\u0660",
    "Agent +\u096f\u0967 \u096f\u096e\u096d\u096c\u096b \u096a\u0969\u0968\u0967\u0966",
    "Agent 98765\u201343210",
    "Agent 050/123/4567",
    "Agent AB1234567",
    "Agent P\u2013\u0661\u0662\u0663\u0664\u0665\u0666\u0667",
    `${"Invented ".repeat(13)}98765 43210`,
  ]) {
    assert.equal(cleanRecruiter({ name }).name, "", name);
  }
  assert.equal(cleanRecruiter({ name: "Invented 24/7 Manpower" }).name, "Invented 24/7 Manpower");
  assert.equal(recruiterKey("  ＩＮＶＥＮＴＥＤ   Agency "), recruiterKey("invented agency"));
  assert.equal(recruiterKey("Straße"), recruiterKey("STRASSE"));
});

interface Call {
  query: string;
  variables: any;
  token: string | null;
}

function harness(replies: (call: Call) => unknown) {
  const calls: Call[] = [];
  const saved = new Map<string, string>();
  const store: SessionStore = {
    getItem: (key) => saved.get(key) ?? null,
    setItem: (key, value) => void saved.set(key, value),
    removeItem: (key) => void saved.delete(key),
  };
  const fake = async (_url: unknown, init?: RequestInit) => {
    const headers = init!.headers as Record<string, string>;
    const call = { ...JSON.parse(String(init!.body)), token: headers.authorization ?? null };
    calls.push(call);
    if (call.query.includes("authenticateWithUsername")) {
      return Response.json({
        data: {
          authenticateWithUsername: {
            account: { id: 7, permissionRoles: ["Logged-in User"] },
            jwt: { token: "invented-token" },
          },
        },
      });
    }
    const reply = replies(call);
    return reply instanceof Response ? reply : Response.json(reply);
  };
  const client = createMomenClient({ url: "https://momen.invalid/graphql", store, fetch: fake as typeof fetch });
  return { client, calls, saved };
}

const problem = (expected: string) => (error: unknown) => error instanceof MomenError && error.problem === expected;

test("nothing is asked of Momen before signing in, and signing out forgets the token", async () => {
  const { client, calls, saved } = harness(() => ({ data: {} }));
  await assert.rejects(client.listMine(), problem("signed_out"));
  await assert.rejects(client.saveCase(result([]), "SA"), problem("signed_out"));
  assert.equal(calls.length, 0);
  await client.signUp("invented-worker", "invented-password");
  assert.equal(calls[0].token, null);
  assert.equal(client.session()?.accountId, 7);
  client.signOut();
  assert.equal(saved.size, 0);
});

test("saving sends the stripped columns only", async () => {
  const { client, calls } = harness((call) =>
    call.query.includes("insert_saved_case_one")
      ? { data: { insert_saved_case_one: { id: 3 } } }
      : { data: { insert_case_fact: { affected_rows: 1 } } },
  );
  await client.signIn("invented-worker", "invented-password");
  const warnings: CheckResult["warnings"] = [{ fact: "basic_pay", indicator: "deception", source: null }];
  const pay = row(fact("basic_pay", 1200, "SAR/month"), fact("basic_pay", 900, "SAR/month"));
  assert.equal(await client.saveCase(result([pay], warnings), "SA"), 3);
  assertNoSecrets(calls.slice(1));
  assert.deepEqual(calls[1].variables.object, {
    owner_account_id: 7,
    country: "SA",
    contract_language: "ar",
    changed_count: 1,
    warning_count: 1,
    invented: true,
  });
  assert.equal(calls[1].token, "Bearer invented-token");
  assert.deepEqual(Object.keys(calls[2].variables.objects[0]).sort(), [...FACT_COLUMNS, "saved_case_id"].sort());
});

test("a case whose facts are refused is removed again", async () => {
  const { client, calls } = harness((call) => {
    if (call.query.includes("insert_saved_case_one")) return { data: { insert_saved_case_one: { id: 3 } } };
    if (call.query.includes("insert_case_fact")) {
      return { errors: [{ extensions: { classification: "TABLE_ACCESS" }, message: "secret SQL P1234567" }] };
    }
    return { data: { delete_saved_case: { affected_rows: 1 } } };
  });
  await client.signIn("invented-worker", "invented-password");
  const pay = row(fact("basic_pay", 1200, "SAR/month"), fact("basic_pay", 900, "SAR/month"));
  await assert.rejects(client.saveCase(result([pay]), "SA"), (error: Error) => {
    assert.ok(!error.message.includes("P1234567"));
    return problem("refused")(error);
  });
  assert.ok(calls.at(-1)!.query.includes("delete_saved_case"));
});

test("recruiter details travel only when sharing is turned on", async () => {
  const { client, calls } = harness(() => ({ data: { ok: true } }));
  await client.signIn("invented-worker", "invented-password");
  await client.setSharing(3, { shared: true, recruiter: { name: " Invented  Agency ", licence: "P1234567" } });
  assert.ok(calls[1].query.includes("delete_case_share") && calls[1].query.includes("insert_case_share_one"));
  assert.deepEqual(calls[1].variables.object, {
    saved_case_id: 3,
    recruiter_name: "Invented Agency",
    recruiter_licence: null,
  });
  await client.setSharing(3, { shared: false });
  assert.ok(!calls[2].query.includes("insert_case_share_one"));
  assert.deepEqual(calls[2].variables, { id: 3 });
});

test("my list asks for my own cases only", async () => {
  const { client, calls } = harness(() => ({ data: { saved_case: [] } }));
  await client.signIn("invented-worker", "invented-password");
  assert.deepEqual(await client.listMine(), []);
  assert.deepEqual(calls[1].variables, { me: 7 });
});

test("an expired token signs the person out", async () => {
  const { client, saved } = harness(() => new Response('{"error":"Forbidden"}', { status: 403 }));
  await client.signIn("invented-worker", "invented-password");
  await assert.rejects(client.listMine(), problem("signed_out"));
  assert.equal(saved.size, 0);
});

test("a sign-in refusal inside a normal reply also forgets the token", async () => {
  const { client, saved } = harness(() => ({ errors: [{ extensions: { classification: "UNAUTHENTICATED" } }] }));
  await client.signIn("invented-worker", "invented-password");
  await assert.rejects(client.listMine(), problem("signed_out"));
  assert.equal(saved.size, 0);
});

test("any form of signed-out reply forgets the token", async () => {
  const errors = [{ extensions: { classification: "OTHER" } }, { extensions: { classification: "ACCOUNT_NOT_AUTHENTICATED" } }];
  const { client, saved } = harness(() => ({ errors }));
  await client.signIn("invented-worker", "invented-password");
  await assert.rejects(client.listMine(), problem("signed_out"));
  assert.equal(saved.size, 0);
});

test("a shared recruiter is only ever a possible match", async () => {
  const share = (id: number, name: string | null, licence: string | null) => ({
    created_at: "2026-12-20T10:00:00Z",
    recruiter_name: name,
    recruiter_licence: licence,
    saved_case: {
      id,
      created_at: "2026-12-19T10:00:00Z",
      country: "SA",
      contract_language: "ar",
      changed_count: 1,
      warning_count: 0,
      invented: true,
      handling_status: "new",
      facts: [{ fact: "basic_pay", status: "changed" }],
    },
  });
  const rows = [
    share(1, "Invented Agency", "INV-1"),
    share(2, "  invented   AGENCY", null),
    share(3, "Another Invented Agency", "inv-1"),
    share(4, null, null),
  ];
  const { client } = harness(() => ({ data: { case_share: rows } }));
  await client.signIn("invented-support", "invented-password");
  const matches = await client.recruiterMatches(1);
  assert.deepEqual(
    matches.map((m) => [m.caseId, m.matchedOn, m.certainty]),
    [
      [2, ["name"], "possible match"],
      [3, ["licence"], "possible match"],
    ],
  );
  assert.deepEqual(await client.recruiterMatches(4), []);
  assert.deepEqual(await client.recruiterMatches(99), []);
});
