import type { ScamCheckWarning } from "@/lib/message-check";

/** Some lines of the message that belong together, with the signs found in them. No signs: plain text. */
export interface Passage {
  text: string;
  signs: ScamCheckWarning[];
}

const oneSpace = (text: string) => text.replace(/\s+/g, " ").trim();

/**
 * Splits the message where signs were found. The service quotes whole lines of the message, without the empty
 * ones. A quote that is nowhere in the message comes back in `elsewhere`, so no sign is ever lost.
 */
export function findLines(message: string, signs: ScamCheckWarning[]): { passages: Passage[]; elsewhere: ScamCheckWarning[] } {
  const lines = message.trim().split(/\r\n|\r|\n/);
  const written = lines.map((text, at) => ({ at, text: oneSpace(text) })).filter((line) => line.text);
  const elsewhere: ScamCheckWarning[] = [];
  let marks: { from: number; to: number; signs: ScamCheckWarning[] }[] = [];

  for (const sign of signs) {
    const place = placeOf(sign.quote, written);
    if (place) marks.push({ ...place, signs: [sign] });
    else elsewhere.push(sign);
  }

  // Signs in the same lines share one mark.
  marks.sort((a, b) => a.from - b.from);
  marks = marks.reduce<typeof marks>((all, mark) => {
    const last = all[all.length - 1];
    if (last && mark.from <= last.to) {
      last.to = Math.max(last.to, mark.to);
      last.signs.push(...mark.signs);
    } else all.push(mark);
    return all;
  }, []);

  const passages: Passage[] = [];
  const plain = (from: number, to: number) => {
    const text = lines.slice(from, to).join("\n").replace(/^(\s*\n)+|\s+$/g, "");
    if (text) passages.push({ text, signs: [] });
  };
  let next = 0;
  for (const mark of marks) {
    plain(next, mark.from);
    passages.push({ text: lines.slice(mark.from, mark.to + 1).join("\n"), signs: mark.signs });
    next = mark.to + 1;
  }
  plain(next, lines.length);
  return { passages, elsewhere };
}

function placeOf(quote: string, written: { at: number; text: string }[]) {
  const wanted = quote.split(/\r\n|\r|\n/).map(oneSpace).filter(Boolean);
  if (!wanted.length) return null;
  const first = written.findIndex((_, start) => wanted.every((text, n) => written[start + n]?.text === text));
  if (first >= 0) return { from: written[first].at, to: written[first + wanted.length - 1].at };
  const holds = wanted.length === 1 && written.find((line) => line.text.includes(wanted[0]));
  return holds ? { from: holds.at, to: holds.at } : null;
}

/** For lines that are not in the typed message (a translation, a picture): each quoted text once, with its signs. */
export function byQuote(signs: ScamCheckWarning[]): Passage[] {
  const passages = new Map<string, Passage>();
  for (const sign of signs) {
    const passage = passages.get(sign.quote);
    if (passage) passage.signs.push(sign);
    else passages.set(sign.quote, { text: sign.quote, signs: [sign] });
  }
  return [...passages.values()];
}
