"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { momen } from "@/lib/momen";
import { useLanguage } from "./language";

/** The address of the login screen, which sends the person back to `next` afterwards. */
export const loginHref = (next: string) => `/login?next=${encodeURIComponent(next)}`;

/** Log in or log out, in the bar. Nothing when no account service is connected. */
export function AccountLink() {
  const { t } = useLanguage();
  const path = usePathname();
  const router = useRouter();
  const [signedIn, setSignedIn] = useState(false);

  // Read after mount, and again on each screen: signing in happens on another one.
  useEffect(() => setSignedIn(momen?.session() != null), [path]);

  if (!momen || path.startsWith("/login")) return null;
  if (!signedIn) {
    return (
      <Link href={loginHref(path)} className="nav-link nav-account">
        {t.nav.login}
      </Link>
    );
  }
  return (
    <button
      type="button"
      className="nav-link nav-account"
      onClick={() => {
        momen?.signOut();
        setSignedIn(false);
        router.push("/check");
      }}
    >
      {t.nav.logout}
    </button>
  );
}
