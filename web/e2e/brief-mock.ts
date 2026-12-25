// An offline stand-in for POST /api/case-brief on the service build. It keeps what was sent.
import type { Page, Route } from "@playwright/test";

export const BRIEF_URL = "http://127.0.0.1:8766/api/case-brief";
const CORS = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };

export const STAND_IN = { en: "Stand-in line about this case.", hi: "इस मामले के बारे में नमूना पंक्ति।" };

export const draftFor = (sent: { case: { id: string; invented: boolean } }) => ({
  case_id: sent.case.id,
  invented: sent.case.invented,
  status: "draft",
  approved_by: null,
  notice_en: "Stand-in draft, to be checked.",
  notice_hi: "नमूना मसौदा, जाँचें।",
  sections: { summary: [STAND_IN] },
});

type Reply = (route: Route, sent: any) => Promise<void>;

export const good: Reply = (route, sent) => route.fulfill({ headers: CORS, json: draftFor(sent) });
export const busy: Reply = (route) => route.fulfill({ status: 503, headers: CORS, json: { error: "service_busy" } });
export const nonsense: Reply = (route) => route.fulfill({ headers: CORS, body: "<html>hello</html>" });
export const away: Reply = (route) => route.abort();

/** Answers with `replies` in turn, repeating the last. Returns the bodies of the requests. */
export async function briefService(page: Page, ...replies: Reply[]) {
  const sent: any[] = [];
  await page.route(BRIEF_URL, async (route) => {
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: CORS });
    const body = route.request().postDataJSON();
    sent.push(body);
    await (replies[Math.min(sent.length, replies.length) - 1] ?? good)(route, body);
  });
  return sent;
}
