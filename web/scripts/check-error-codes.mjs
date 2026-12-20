// Fails when the error codes the app words (SERVICE_CODES in src/lib/api/types.ts)
// differ from the table in api/README.md. Run from web/: npm run error-codes:check
import { readFileSync } from "node:fs";

const readme = readFileSync(new URL("../../api/README.md", import.meta.url), "utf8");
const types = readFileSync(new URL("../src/lib/api/types.ts", import.meta.url), "utf8");

// Rows of the table that start with an HTTP status: "| 400 | `code`, `code` |" or "| 502 / 503 | `a` / `b` |".
const documented = new Set();
for (const line of readme.split("\n")) {
  const cells = line.split("|").map((cell) => cell.trim());
  if (cells.length < 4 || !/^\d{3}(\s*\/\s*\d{3})*$/.test(cells[1])) continue;
  for (const [, code] of cells[2].matchAll(/`([a-z0-9_]+)`/g)) documented.add(code);
}

const block = types.match(/SERVICE_CODES = \[([\s\S]*?)\] as const/);
if (!block) throw new Error("SERVICE_CODES not found in src/lib/api/types.ts");
const worded = new Set([...block[1].matchAll(/"([a-z0-9_]+)"/g)].map((match) => match[1]));

const missing = [...documented].filter((code) => !worded.has(code));
const extra = [...worded].filter((code) => !documented.has(code));
if (documented.size === 0) throw new Error("No error codes found in the api/README.md table");
if (missing.length || extra.length) {
  console.error("Error codes differ between api/README.md and web/src/lib/api/types.ts.");
  if (missing.length) console.error(`  In the README but not worded by the app: ${missing.join(", ")}`);
  if (extra.length) console.error(`  Worded by the app but not in the README: ${extra.join(", ")}`);
  process.exit(1);
}
console.log(`All ${documented.size} error codes in api/README.md have wording in the app.`);
