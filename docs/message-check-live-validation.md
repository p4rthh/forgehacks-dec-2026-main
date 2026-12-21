# Invented-message live validation (21 Dec 2026)

This is a small live run against `check_job_post` only. Every message and the image were invented test material. The exact message text is intentionally not repeated here. The image was the repository's labelled-invented Hinglish demo fixture. Kariaa returned no `Mcp-Session-Id` header but accepted the initialized notification and tool call without one; the client supports both forms.

| Case | Expected | Actual signs/result | Assessment |
| --- | --- | --- | --- |
| English, no consent | Local-only control; no known sign | `no_signs_found`, Kariaa `not_sent` | Correct; not presented as a completed external check. |
| Named-company English, consent | No known sign | `no_signs_found`, Kariaa `checked` | Correct. |
| Upfront fee | Fee sign | Kariaa `upfront_fee`, `no_company_named` | Caught. |
| Original passport demand | Passport-retention sign | SameDeal `original_passport_demand`; Kariaa `no_company_named` | SameDeal caught it; Kariaa missed the passport demand. |
| Urgent fee | Urgency and fee signs | Kariaa `upfront_fee`, `urgency_pressure`, `no_company_named` | Caught. |
| No company named | Missing-company sign | Kariaa `no_company_named` | Caught. |
| “Never keep your passport” | No passport-demand sign; no company details | Kariaa `no_company_named` | Correct negation handling. |
| Passport copy request | No passport-demand sign; no company details | Kariaa `no_company_named` | Correct copy handling. |
| Hindi, no company named | Translation then missing-company sign | Kariaa `no_company_named` | Caught. |
| Hinglish upfront fee | Translation then fee sign | Kariaa `upfront_fee`, `no_company_named` | Caught. |
| Personal email | SameDeal personal-email sign | SameDeal `personal_email_address`; Kariaa `no_company_named` | Caught locally before redaction. |
| Hinglish image fixture | Image translation and check complete | Kariaa `urgency_pressure`, `no_company_named` | Completed after the sessionless-MCP fix. |

Known miss: Kariaa did not flag the original-passport demand; SameDeal's local rule remains beside Kariaa warnings for that reason. There were no false alarms against the expected signs. `no_company_named` is shown as a missing-information sign, not a claim that a job is unsafe or fraudulent.
