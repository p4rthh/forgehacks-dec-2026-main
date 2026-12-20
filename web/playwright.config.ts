import { defineConfig } from "@playwright/test";

const PORT = 3100;
// The same app built with NEXT_PUBLIC_SAMEDEAL_API_URL set, for the upload tests: the service is
// mocked in e2e/upload.spec.ts and real (started by CI) in e2e/endpoint.spec.ts.
const SERVICE_PORT = 3101;

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "phone", use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
    { name: "desktop", use: { viewport: { width: 1440, height: 900 } } },
  ],
  webServer: [
    {
      command: `npm run start -- --port ${PORT}`,
      url: `http://localhost:${PORT}`,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `NEXT_DIST_DIR=.next-service npm run start -- --port ${SERVICE_PORT}`,
      url: `http://localhost:${SERVICE_PORT}`,
      reuseExistingServer: !process.env.CI,
    },
  ],
});
