import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // A second build, pointed at a mocked check service, is used by the upload test.
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
};

export default nextConfig;
