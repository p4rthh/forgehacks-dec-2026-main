// Offline: npm run test:service. What is sent to the case brief address, and what is taken from a reply.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import type { ComparedFact } from "../api/types";
import { briefRequest, readBrief, requestBrief, SECTION_TITLES, type BriefCaseData } from "./service";

const quoted = { source_text: "QUOTE-FROM-CONTRACT", page: 3, reading_a: "A", reading_b: "B" };
const row: ComparedFact = {
  fact: "basic_pay",
  status: "changed",
  change_direction: "worse",
  currency_rounding: { rate_date: "2026-12-01", allowance_percent: 2, change_percent: 30 },
  promise: { fact: "basic_pay", status: "read", value: 1500, unit: "SAR/month", ...quoted },
  contract: { fact: "basic_pay", status: "read", value: 1200, unit: "SAR/month", ...quoted },
};
const item: BriefCaseData & Record<string, unknown> = {
  id: "7",
  date: "2026-12-20",
  country: "SA",
  contractLanguage: "ar",
  status: "new",
  invented: false,
  facts: [row],
  warnings: [{ fact: "basic_pay", indicator: "deception", source: null }],
  recruiter: { name: "Invented Agency", licence: "" },
  // Things a case screen holds that must not leave.
  savedId: 7,
  shared: true,
  matches: [{ id: "8" }],
  owner: "Invented Worker",
};

test("only the fields the address lists are sent, without quotes", () => {
  const sent = briefRequest(item, [{ ...item, id: "8", recruiter: { name: "", licence: "" } }]);
  assert.deepEqual(Object.keys(sent), ["case", "matches"]);
  assert.deepEqual(Object.keys(sent.case), [
    "id", "openedOn", "country", "contractLanguage", "invented", "status", "facts", "warnings", "recruiter",
  ]);
  assert.deepEqual(sent.case.facts[0], {
    fact: "basic_pay",
    status: "changed",
    change_direction: "worse",
    promise: { fact: "basic_pay", status: "read", value: 1500, unit: "SAR/month" },
    contract: { fact: "basic_pay", status: "read", value: 1200, unit: "SAR/month" },
  });
  assert.deepEqual(sent.case.warnings, [{ fact: "basic_pay", indicator: "deception" }]);
  assert.equal("recruiter" in sent.matches[0], false);
  assert.equal(JSON.stringify(sent).includes("QUOTE-FROM-CONTRACT"), false);
  assert.equal(JSON.stringify(sent).includes("Invented Worker"), false);
});

test("a real case is never sent as invented, and matches are limited", () => {
  for (const invented of [false, undefined, null, "true", 1]) {
    const real = { ...item, invented: invented as unknown as boolean };
    assert.equal(briefRequest(real, [real]).case.invented, false, String(invented));
    assert.equal(briefRequest(real, [real]).matches[0].invented, false, String(invented));
  }
  const many = Array.from({ length: 40 }, (_, i) => ({ ...item, id: String(100 + i) }));
  assert.equal(briefRequest(item, many).matches.length, 30);
});

const line = { en: "Basic pay changed.", hi: "मूल वेतन बदला।", ids: ["case:7"], by: "code" };
const good = {
  case_id: "7",
  invented: false,
  status: "draft",
  approved_by: null,
  notice_en: "A draft.",
  notice_hi: "मसौदा।",
  sections: { key_changes: [line], summary: [line], pattern: [] },
};

test("a draft for this case is shown in the usual order of sections", () => {
  const brief = readBrief(good, item);
  assert.deepEqual(brief?.sections.map((s) => s.id), ["summary", "key_changes"]);
  assert.deepEqual(brief?.sections[0].lines, { en: [line.en], hi: [line.hi] });
  assert.deepEqual(brief?.notice, { en: "A draft.", hi: "मसौदा।" });
});

test("anything else is refused, and an empty draft is not shown as one", () => {
  const bad: unknown[] = [
    null,
    "draft",
    [],
    {},
    { ...good, case_id: "8" },
    { ...good, status: "approved" },
    { ...good, approved_by: "someone" },
    { ...good, invented: true },
    { ...good, invented: "false" },
    { ...good, notice_en: "" },
    { ...good, notice_hi: 5 },
    { ...good, notice_en: "a".repeat(4001) },
    { ...good, sections: [] },
    { ...good, sections: {} },
    { ...good, sections: { summary: [] } },
    { ...good, sections: { summary: "text" } },
    { ...good, sections: { summary: [{ en: "a" }] } },
    { ...good, sections: { summary: [{ en: "a", hi: { x: 1 } }] } },
    { ...good, sections: { summary: [{ en: "a".repeat(2001), hi: "b" }] } },
    { ...good, sections: { summary: Array(201).fill(line) } },
    { ...good, sections: { summary: [line], extra: [line] } },
  ];
  for (const reply of bad) assert.equal(readBrief(reply, item), null, JSON.stringify(reply)?.slice(0, 120));
});

const answer = (body: string, status = 200) => (async () => new Response(body, { status })) as typeof fetch;

test("a service that fails, talks nonsense, is away or is slow gives a failure that can be tried again", async () => {
  const ask = (fetcher: typeof fetch, timeoutMs?: number) =>
    requestBrief(item, [], "http://service.invalid", { fetcher, timeoutMs });
  assert.equal((await ask(answer(JSON.stringify(good)))).ok, true);
  for (const fetcher of [
    answer(JSON.stringify(good), 503),
    answer("<html>busy</html>"),
    answer("{}"),
    answer(JSON.stringify({ ...good, padding: "a".repeat(600_000) })),
  ]) {
    assert.deepEqual(await ask(fetcher), { ok: false, offline: false });
  }
  const away = (async () => {
    throw new TypeError("network");
  }) as typeof fetch;
  assert.deepEqual(await ask(away), { ok: false, offline: true });
  const slow = ((_url: unknown, init?: RequestInit) =>
    new Promise((_, reject) => init?.signal?.addEventListener("abort", () => reject(new Error("aborted"))))) as typeof fetch;
  assert.deepEqual(await ask(slow, 5), { ok: false, offline: true });
});

test("the section headings are the ones case_agent/text.py writes", () => {
  const python = readFileSync("../case_agent/text.py", "utf8");
  const block = /SECTIONS: dict\[str, Pair\] = \{([\s\S]*?)\n\}/.exec(python)![1];
  const written = Object.fromEntries(
    [...block.matchAll(/"(\w+)": \("([^"]+)", "([^"]+)"\)/g)].map(([, id, en, hi]) => [id, { en, hi }]),
  );
  assert.deepEqual(SECTION_TITLES, written);
  assert.deepEqual(Object.keys(SECTION_TITLES), Object.keys(written));
});
