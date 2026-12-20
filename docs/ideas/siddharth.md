# ForgeHacks sponsor-led ideas

**Shortlist, strongest first** — RoleProof (Open Innovation), CourseRepair (AI + Education), DrillBacklog (AI for Social Good), AccessReceipt (AI + Cybersecurity).

## Event and sponsor assumptions

- The rules distinguish the December 19 kickoff from the December 20–27 submission window. The team uses Sunday, December 20 at 10:30 PM IST through Sunday, December 27 at 10:30 PM IST for building and submission. The event homepage labels December 19 as the hacking start. The demo must fit within three minutes. [Official rules](https://forgehacks-december-2026.devpost.com/rules) · [Devpost overview](https://forgehacks-december-2026.devpost.com/) · [Event homepage](https://www.forgehacks.dev/)
- The previous event’s results differ between the event homepage and the Devpost update on healthcare. For past-winner comparisons, the descriptions below come from the relevant project listings. [Past winners announcement](https://forgehacks-2026.devpost.com/updates/46942-meet-the-winners) · [Event homepage](https://www.forgehacks.dev/#past)
- Adaption's Responses API supports text and image inputs and remote MCP tools. Use it for semantic extraction or matching. Validate schema and source references in the application and measure results on labeled fixtures against a simple baseline. Momen supplies the role-aware database API and Actionflows. Linear supplies issue creation and status updates for approved work. Kariaa supplies public job search and job details where live labor-market evidence is needed. Access and availability are kickoff checks. [Adaption Responses API](https://docs.adaptionlabs.ai/inference-stacks/generate-a-model-response) · [Momen runtime API](https://docs.momen.app/docs/code/runtime_api/) · [Linear GraphQL](https://linear.app/developers/graphql) · [Linear webhooks](https://linear.app/developers/webhooks) · [Kariaa MCP](https://www.kariaa.com/mcp)
- The other sponsor roles are scoped to development, independent fixture review, recording or post-event validation. Fulminare's own cloud workspace is a build aid. Tin's Growth perk is announced for after the event. CleanShot recording requires a Mac with access. NordVPN is an optional encrypted connection for eligible teammates and a demo connectivity check. [Devpost perks and prizes](https://forgehacks-december-2026.devpost.com/) · [Fulminare](https://fulmina.re/pricing) · [Tin Computer](https://tin.computer/plans/growth-plan) · [CleanShot](https://cleanshot.com/features) · [NordVPN](https://nordvpn.com/features/vpn-encryption/)


## 1. RoleProof · Open Innovation

**Pitch.** Give a career advisor and a student a portfolio plan where every proposed skill claim links to a current job requirement and an artifact the student can show.

**User and problem.** A community-college career advisor preparing students for entry-level analyst roles sees résumé claims without supporting work and job postings with vague or duplicated requirements. NACE gives advisors a common language for assessing competencies. The FTC documents risks for students responding to recruiting offers. The demo focuses on the evidence review rather than offer classification. [NACE career readiness competencies](https://www.naceweb.org/docs/default-source/default-document-library/2025/career-readiness/competencies/nace-career-readiness-competencies-december-2025.pdf) · [FTC student job-search guidance](https://consumer.ftc.gov/consumer-alerts/2025/05/college-students-avoid-scammers-while-you-job-hunt)

**Workflow.** Query Kariaa by role and geography. Save canonical postings and the time of retrieval. Adaption maps quoted requirement spans to excerpts from a student’s redacted project artifacts. Deduplicate job requirements and classify each match as supported, partial or missing. Verify that both cited spans exist before displaying a claim. An advisor adjudicates in Momen, then approves a portfolio assignment for Linear. Compare accepted matches with keyword overlap on labeled fixtures and inspect recurring false positives. Keep job applications outside the workflow.

**First 20 seconds.** Open a current analyst posting and a sample dashboard. The dashboard supports a visualization claim. The data-cleaning claim lights up as missing evidence. The advisor approves a task to add a reproducible cleaning log and opens its Linear issue.

**Comparables.** Lightcast offers normalized skill extraction and labor market data. RoleProof connects a quoted requirement to demonstrable student work and tracks advisor-approved follow-up. Lead Time uses dated external signals to support business decisions. Here the evidence is a current job posting paired with independently reviewable portfolio work. [Lightcast skills FAQ](https://docs.lightcast.io/lightcast-api/docs/faqs) · [Lead Time](https://devpost.com/software/lead-time)

**Split.** Parth handles Kariaa ingestion and demo posting selection. Siddharth builds cited matching, validation and evaluation. Yash builds the Momen advisor review and Linear handoff.

**Biggest risk.** Sparse or duplicated entry-level listings could make the recommendation unstable. Before committing at kickoff, sample the chosen role and geography. Keep a clearly dated replay of public posting excerpts available if the live feed fails.

## 2. CourseRepair · AI + Education

**Pitch.** Show a course author which accessibility repairs survived the next slide revision, with evidence the reviewer can check.

**User and problem.** An instructional designer preparing revised lecture slides needs to find missing descriptions, heading problems and reading-order issues while preserving the lesson. UC Davis’s guidance names these recurring authoring tasks. WCAG gives the evidence criteria. [UC Davis course materials checklist](https://accessibility.ucdavis.edu/digital/checklists/course-materials) · [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

**Workflow.** Upload two versions of a small slide deck. Extract slide text, object order and existing descriptions. Use deterministic checks for missing structure and Adaption vision for context-specific description drafts or uncertain reading-order candidates. Tie findings to slide and element IDs. Momen stores reviewer decisions. Linear tracks an approved fix and the evidence produced when the next revision is rechecked. Compare model suggestions to an author-reviewed fixture and expose cases requiring a human. Scope the demo to missing descriptions and reading order.

**First 20 seconds.** Play a short screen-reader walkthrough of a sample slide. Show the missing diagram description and its source image, then switch to a version with an approved description and the finding marked resolved after recheck.

**Comparables.** Ally produces accessible alternative formats from course material. CourseRepair follows author fixes across revisions and hands off verified findings. StudyMate turns slide content into an interactive tutoring experience. This workflow helps authors repair the underlying course materials before students receive them. [Anthology Ally](https://help.anthology.com/ally-lms/en/instructors/alternative-formats/alternative-formats-faqs.html) · [StudyMate project listing](https://forgehacks-2026.devpost.com/project-gallery?page=12)

**Split.** Parth owns deck extraction and revision matching. Siddharth owns multimodal review and labeled examples. Yash builds the reviewer screen, Momen records and Linear handoff.

**Biggest risk.** A plausible but inaccurate description can change instructional meaning. Show the image and its neighboring slide text during review. Require author approval before export and evaluate description fidelity on authored examples.

## 3. DrillBacklog · AI for Social Good

**Pitch.** Turn conflicting observer notes from a tabletop exercise into an improvement plan where every task has evidence, an owner and a closure check.

**User and problem.** A campus exercise coordinator collecting notes from facilities, volunteers and accessibility staff needs to capture disagreements and track corrective actions. FEMA’s improvement-planning material connects findings to corrective actions. The prototype focuses on the work after a completed drill. [FEMA exercise evaluation guidance](https://emilms.fema.gov/is_0360/groups/400.html) · [Washington emergency management exercise resources](https://mil.wa.gov/exercises-and-resources)

**Workflow.** Import fictional timestamped notes from a heat-shelter tabletop. Adaption clusters semantically related observations, extracts supporting spans and flags conflicting accounts. Rules check source IDs and keep contradictions open for review. The coordinator records the resolution in Momen and creates a Linear task after approval. The owner attaches closure evidence and the coordinator rechecks it against the original objective. Compare cluster membership and missed disagreements against a manually coded exercise fixture.

**First 20 seconds.** Show two observers disagreeing about whether the accessibility notice reached a shelter desk. The timeline groups the observations, highlights the conflict and opens a coordinator-approved follow-up with the original notes visible.

**Comparables.** Veoci covers exercise management and improvement plans. DrillBacklog takes simple note exports and shows exactly where observers agree or diverge, then follows the correction in an existing work queue. Prakira turns forecast information into household actions. DrillBacklog uses completed exercise observations to help institutions improve their plans. [Veoci](https://veoci.com/healthcare/healthcare-solutions/exercises) · [Prakira project listing](https://forgehacks-2026.devpost.com/project-gallery?page=1)

**Split.** Parth authors the tabletop and observer fixtures. Siddharth handles extraction, contradiction review and scoring. Yash owns Momen review, Linear lifecycle and demo recording.

**Biggest risk.** Model clustering could hide a minority observation with real significance. Keep every original note visible, test deliberate contradictions and let reviewers split or merge groups.

## 4. AccessReceipt · AI + Cybersecurity

**Pitch.** Let a small nonprofit’s IT owner review access across disconnected tools and produce a source-linked receipt for every decision.

**User and problem.** A volunteer IT administrator reviews accounts spanning shared resources and team tools against a written access policy. Owner names vary between exports and policy exceptions are easy to lose. NIST CSF 2.0 identifies review of access permissions and separation of duties as security outcomes. [NIST CSF 2.0](https://doi.org/10.6028/NIST.CSWP.29)

**Workflow.** Import fictional membership and shared-resource exports plus an approved policy excerpt. Adaption proposes identity aliases and cites policy passages. A deterministic comparison flags discrepancies only after identity confirmation and records the relevant exception or open question. Momen stores reviewer decisions. Approved follow-up creates a Linear issue with the minimal details necessary. A second export and reviewer approval close the case. Evaluate alias matching and compare anomaly detection against a direct string-match baseline. The application consumes exports and the administrator makes access changes in the source tool.

**First 20 seconds.** Show a fictional former volunteer appearing under two spellings. The reviewer confirms the alias, sees the stale share next to the governing policy and approves a tracked review task.

**Comparables.** Microsoft Entra supports recurring identity governance reviews. AccessReceipt targets small teams reviewing heterogeneous document exports and policy evidence without an identity provider integration. PayZen reconciles submitted payment proof with bank records. AccessReceipt reconciles access exports with policy and reviewer attestation. [Microsoft Entra](https://learn.microsoft.com/en-us/entra/id-governance/deploy-access-reviews) · [PayZen project listing](https://forgehacks-2026.devpost.com/project-gallery?page=1)

**Split.** Parth owns the import schemas and policy fixtures. Siddharth owns identity matching, deterministic comparisons and evaluation. Yash builds Momen review, Linear routing and receipt export.

**Biggest risk.** A false identity match can misdirect a review. Require explicit reviewer confirmation for uncertain matches and include conflicting aliases in the demo fixture.

## Sponsor roles by idea

These are planned uses. Runtime integration is strongest where a sponsor directly supplies source data, semantic processing, review state or follow-through. Development and presentation tools are useful where available.

| Sponsor | RoleProof | CourseRepair | DrillBacklog | AccessReceipt |
| --- | --- | --- | --- | --- |
| Adaption | Match job requirements to portfolio evidence | Interpret slide images in context | Cluster notes and surface conflicting evidence | Link aliases and cite policy passages |
| Momen | Store posting snapshots and advisor decisions | Store findings, revisions and reviewer decisions | Store observations, objectives and sign-off | Store evidence references and attestations |
| Linear | Track approved portfolio assignments | Track confirmed repairs through recheck | Assign corrective actions and track closure | Track approved follow-up and receipt status |
| Kariaa | Supply live job postings and details through MCP | No planned role | No planned role | No planned role |
| DevSwarm | Isolate ingestion, matching and UI development | Parallelize parsing, evaluation and UI work | Isolate import, model and review work | Isolate fixture ingestion, comparisons and UI |
| Fulminare | Review ambiguous synthetic evidence fixtures during development | Review proposed descriptions on synthetic slides | Critique whether synthetic notes adequately represent conflicts | Review synthetic alias edge cases |
| ProjectAAL | Prototype and debug the advisor interface | Prototype and debug the before/after view | Prototype and debug the evidence timeline | Prototype and debug the receipt view |
| CodeCrafters | HTTP fundamentals reference for integration builders | Parsing and HTTP fundamentals reference | HTTP fundamentals reference for webhook handling | Parsing and HTTP fundamentals reference |
| Tin Computer | Post-event campus outreach experiment if the perk is available | Post-event adoption experiment with accessibility offices | Post-event coordinator outreach experiment | Post-event outreach experiment with volunteer IT admins |
| NordVPN | Optional demo connectivity check on an eligible teammate’s device | Optional demo connectivity check | Optional demo connectivity check | Optional demo connectivity check |
| CleanShot | Record job-to-evidence walkthrough | Record revision comparison | Record conflicting notes and closure | Record evidence and approval path |
| Vishnu Murthy Foundation | Prize sponsor | Prize sponsor | Prize sponsor | Prize sponsor |

[DevSwarm](https://github.com/devswarm-ai/devswarm) · [Fulminare](https://fulmina.re/pricing) · [ProjectAAL](https://projectaal.com/support) · [CodeCrafters](https://codecrafters.io/) · [Tin Computer](https://tin.computer/plans/growth-plan) · [NordVPN](https://nordvpn.com/features/vpn-encryption/) · [CleanShot](https://cleanshot.com/features) · [Official sponsor roster and foundation prize](https://forgehacks-december-2026.devpost.com/)

**Kickoff check.** For the chosen idea, prove one cited model result, one Momen review and one linked Linear issue before expanding the scope. For RoleProof, also confirm live postings for the demo role and location. Reserve the final day for fixture-based evaluation, failure-path checks and recording. This is a planning assumption.
