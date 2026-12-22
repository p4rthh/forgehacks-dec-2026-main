# SameDeal web app

```
npm install
npm run dev          # http://localhost:3000
npm run typecheck
npm run build
npx playwright install chromium && npm run test:e2e   # builds nothing; run build first
```

No other service is needed. The home page (`/`) is the hero; the form is at `/check`. "Try an example" on the home page, or "Try the example" on `/check`, walks one invented case.

- **Data:** every screen reads through `src/lib/api/client.ts`. The example and the support-group cases come from `src/lib/api/demo-data.json`, which is real output of the comparison engine (`engine/`) on invented readings. The example is the invented Saudi case of `testset/demo`, the same story as the home page: its words and readings are taken from there, and the build fails if the outcome differs from `testset/demo/expected.json`. The same script writes `e2e/every-row.json`, a test-only pair with every kind of row. Rebuild both with `npm run demo-data` (needs Python 3.12; it runs `scripts/build-demo-data.py` from the repo root). `npm run demo-data:check` fails if it is out of date, and CI runs it.
- **Real checks:** set `NEXT_PUBLIC_SAMEDEAL_API_URL` (for example `http://localhost:8000`) and uploads go to `POST /api/checks` (multipart: `promise_text` or `promise_file`, plus `contract_file`, issue #19). The upload has a time limit of its own, apart from the one for the reading. Results are kept in memory only. Without it the upload screen says so and offers the demo. Every error code in `api/README.md` has its own message in `src/copy.ts` (`problems`, English and Hindi); the app picks the message from the `error` code alone, and an unknown code gets a general message with the code shown. `npm run error-codes:check` fails if `api/README.md` and `SERVICE_CODES` in `src/lib/api/types.ts` differ.
- **Check service clients:** `npm run test:service` runs `src/lib/message-check.ts`, `src/lib/job-market.ts` and the contract check client against real replies of the service, offline. The replies are in `src/lib/service-replies.json`; rebuild them with `npm run service-replies` after a change in `api/` or `engine/`. CI runs the test and fails if they are out of date.
- **Types:** `src/lib/api/types.ts` mirrors `api/formats.py`. Change both together.
- **Upload tests:** both use a second build (`npm run build:service`, port 3101) whose service URL is `http://127.0.0.1:8766`. `e2e/upload.spec.ts` mocks that URL, so it needs no service. `e2e/endpoint.spec.ts` talks to the real check service in fixture mode, with nothing mocked. CI starts it (`.github/workflows/web.yml`). To run it yourself, from the repository root start the service as `api/README.md` says, with `SAMEDEAL_FAKE_READERS=1` and `SAMEDEAL_ALLOWED_ORIGINS=http://localhost:3101`, then run `SAMEDEAL_REAL_ENDPOINT=1 npm run test:e2e` here. Without that variable (and outside CI) those tests are skipped.
- **Wording:** all English and Hindi text is in `src/copy.ts`.
- **Look:** colours, type and spacing are tokens in `src/app/tokens.css`. The home page has its own at the top of `src/components/home/home.module.css`, and the colours of its fox are in `src/fox/look.ts`.
- **App screens:** each screen has one CSS file beside it (`check.module.css`, `checking.module.css`, `result.module.css`, `message.module.css`), with its sizes at the top. The rows of terms, on the result and the saved cases, are in `src/components/comparison.tsx` and its CSS file.
- **Screenshots:** the Playwright test writes them to `screens/` at 390x844 and 1440x900. CI uploads them as the `screens` artifact.
