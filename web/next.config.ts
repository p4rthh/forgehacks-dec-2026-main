import type { NextConfig } from "next";

const address = (name: string) => (process.env[name] ?? "").trim();
const service = address("NEXT_PUBLIC_SAMEDEAL_API_URL");
const momen = address("NEXT_PUBLIC_MOMEN_GRAPHQL_URL");
const usable = (value: string) => /^https?:\/\//.test(value) && URL.canParse(value);

// A live site with a missing or half-typed address looks fine and checks nothing, so its build stops
// here. Only Vercel's production build: CI, previews and local builds may leave both unset.
if (process.env.VERCEL_ENV === "production") {
  for (const [name, value] of [["NEXT_PUBLIC_SAMEDEAL_API_URL", service], ["NEXT_PUBLIC_MOMEN_GRAPHQL_URL", momen]]) {
    if (!value.startsWith("https://") || !usable(value)) throw new Error(`${name} must be set to an https:// address`);
  }
}

// The only places the pages may send anything: this site, the check service and Momen.
const connect = ["'self'", ...[service, momen].filter(usable).map((value) => new URL(value).origin)];

// Next writes small inline scripts and styles into its static pages, hence 'unsafe-inline'.
const policy = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  "worker-src 'self' blob:",
  `connect-src ${connect.join(" ")}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const headers = [
  { key: "Content-Security-Policy", value: policy },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // A second build, pointed at a mocked check service, is used by the upload test.
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  // `next dev` needs eval, which the policy refuses, so the headers are for built sites only.
  headers: async () => (process.env.NODE_ENV === "production" ? [{ source: "/:path*", headers }] : []),
};

export default nextConfig;
