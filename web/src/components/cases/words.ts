import type { Lang } from "@/copy";

/** "15 Dec 2026", from an ISO date. */
export function showDate(lang: Lang, iso: string): string {
  const date = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString(lang === "hi" ? "hi-IN-u-nu-latn" : "en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}
