const HOME = "/cases";

/** Where to go after logging in. Only a page of this site is accepted, never another address. */
export function nextPath(value: string | null): string {
  if (!value) return HOME;
  try {
    const base = "http://samedeal.invalid";
    const url = new URL(value, base);
    if (!value.startsWith("/") || url.origin !== base || url.pathname.startsWith("//") || /^\/login\/*$/.test(url.pathname)) return HOME;
    return url.pathname + url.search + url.hash;
  } catch {
    return HOME;
  }
}
