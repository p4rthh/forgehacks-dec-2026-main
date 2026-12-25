import { Hind, Khand, Schibsted_Grotesk } from "next/font/google";

// Two roles. Any screen can use them: put `fontRoles` on an element, then read --font-display and --font-text.

/** Big headlines and the wordmark, in both scripts. */
const display = Khand({ subsets: ["latin", "devanagari"], weight: "700", variable: "--font-display", display: "swap" });
/** Everything else. Schibsted Grotesk has no Devanagari letters, so Hind stands behind it for Hindi. */
const textLatin = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-text", display: "swap" });
const textHindi = Hind({ subsets: ["devanagari"], weight: ["400", "500", "600"], variable: "--font-text-hindi", display: "swap", preload: false });

export const fontRoles = `${display.variable} ${textLatin.variable} ${textHindi.variable}`;
