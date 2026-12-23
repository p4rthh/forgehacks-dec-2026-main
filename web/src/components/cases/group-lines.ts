/** The first words in “…” of a line: the term it is about. Words after a colon are the quote from the source. */
const TERM = /(?<!: )“[^”]*”/;

/**
 * Lines that say the same about different terms become one line that names all of them:
 * "… about “Basic pay”, “Job title”. Source: …". Nothing else in a line changes.
 */
export function groupLines(lines: string[]): string[] {
  const groups = new Map<string, string[]>();
  for (const line of lines) {
    const key = line.replace(TERM, "“”");
    groups.set(key, [...(groups.get(key) ?? []), TERM.exec(line)?.[0] ?? ""]);
  }
  return [...groups].map(([key, terms]) => key.replace("“”", () => [...new Set(terms)].join(", ")));
}
