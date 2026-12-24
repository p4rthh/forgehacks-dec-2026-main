// Fails when the reasons a photo can be sent back for (reader/preprocess.py and the service's own
// check) differ from RETAKE_REASONS in src/lib/api/types.ts, which copy.ts must word in both languages.
// Run from web/: npm run retake-reasons:check
import { readFileSync } from "node:fs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const sources = read("../../reader/preprocess.py") + read("../../api/check_server.py");
const sent = new Set([...sources.matchAll(/"reason": "([a-z_]+)"/g)].map((match) => match[1]));

const block = read("../src/lib/api/types.ts").match(/RETAKE_REASONS = \[([\s\S]*?)\] as const/);
if (!block) throw new Error("RETAKE_REASONS not found in src/lib/api/types.ts");
const worded = new Set([...block[1].matchAll(/"([a-z_]+)"/g)].map((match) => match[1]));

const missing = [...sent].filter((reason) => !worded.has(reason));
const extra = [...worded].filter((reason) => !sent.has(reason));
if (sent.size === 0) throw new Error("No retake reasons found in the reader");
if (missing.length || extra.length) {
  console.error("Retake reasons differ between the service and src/lib/api/types.ts.");
  if (missing.length) console.error(`  Sent by the service but not worded by the app: ${missing.join(", ")}`);
  if (extra.length) console.error(`  Worded by the app but never sent: ${extra.join(", ")}`);
  process.exit(1);
}
console.log(`All ${sent.size} retake reasons have wording in the app.`);
