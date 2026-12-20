// Official Government of India contacts for workers abroad. Only details that were
// checked against an official page are listed here. Anything unchecked stays out.
// Last checked 2026-12-18. Wording lives in copy.ts; numbers and links live here.

export const HELPLINE = {
  // Toll free, 24x7, 11 languages. From the Ministry of External Affairs overview of
  // overseas employment (21-04-2026), page 3, and the MEA FAQ for intending emigrants.
  // https://www.mea.gov.in/images/pdf/01-Overview-of-work-of-Overseas-Employment-21-04-2026.pdf
  // https://www.mea.gov.in/issues-of-intending-emigrants.htm
  tollFree: "1800 11 3090",
  tollFreeDial: "1800113090",
  // Chargeable number for callers abroad, from the same overview: "011-26885021".
  overseas: "+91 11 2688 5021",
  overseasDial: "+911126885021",
  sourceUrl: "https://www.mea.gov.in/images/pdf/01-Overview-of-work-of-Overseas-Employment-21-04-2026.pdf",
} as const;

// MADAD, the Ministry of External Affairs consular grievance portal. It is linked from
// https://www.mea.gov.in/ and described at
// https://www.mea.gov.in/consular-complaints-and-grievances.htm
export const MADAD_URL = "https://www.madad.gov.in/madad/";

// eMigrate: check registered recruiting agents and lodge complaints. Named in the MEA FAQ at
// https://www.mea.gov.in/issues-of-intending-emigrants.htm
export const EMIGRATE_URL = "https://emigrate.gov.in/";
