ForgeHacks Sponsor-Led Finalists (Shortened)
Finalists, strongest first: BaitBlock (AI + Cybersecurity · 57.5/60), SafeCorridor (AI for Social Good · 56.5/60), ProofPath (AI + Education · 55.0/60), ScopeGuard (Open Innovation · 54.5/60).
Event, Tournament & Sponsor Grounding
Schedule & rules: Kickoff and perk drops happen Sat Dec 19 at 12:00 PM ET (homepage labels Dec 19 "Hacking starts"), while the official build/submission window runs Sun Dec 20, 10:30 PM IST to Sun Dec 27, 10:30 PM IST; demo video must be ≤3 minutes, and AI coding tools are allowed separately from product AI.
Past-winner pattern: October 2026 saw 3,322 registrants build 756 projects. Top winners (Prakira, AquaPulse, PayZen, SecondLook) paired deterministic code receipts with AI synthesis and explicit uncertainty (note: Healthcare winner is listed as Vaxchecks in the Devpost update vs. AMR Lens on the site). Past judges/mentors include leaders in AI agent security/governance, MCP pipelines, and anti-trafficking AI.
Runtime sponsor stack (verified via docs): Adaption ([Responses API](https://docs.adaptionlabs.ai/inference-stacks/generate-a-model-response/), [Models](https://docs.adaptionlabs.ai/inference-stacks/models/), [AutoScientist](https://docs.adaptionlabs.ai/runbooks/autoscientist-app-walkthrough/), [FAQ](https://docs.adaptionlabs.ai/resources/faq/)) provides multimodal inference, hosted file_search, Remote MCP, 242-language Adaptive Data localization, and <10B AutoScientist fine-tuning; Momen ([Runtime API](https://docs.momen.app/docs/code/runtime_api/)) provides auth, relational DB, GraphQL/Subscriptions, and Actionflows; Linear ([Agents](https://linear.app/developers/agents), [Webhooks](https://linear.app/developers/webhooks)) provides GraphQL issues, HMAC/SLA webhooks, and Native Agents (app:assignable); Kariaa ([MCP](https://www.kariaa.com/mcp)) provides no-key public MCP tools (search_jobs, get_job, check_job_post, estimate_pay) plus paid_tasks.
Build, test & present sponsors: DevSwarm, Fulminare, ProjectAAL, NordVPN, and CleanShot are scoped honestly to development, QA/research, testing, and demo recording; Tin Computer offers an open-source Apache-2.0 MCP (https://app.tin.computer/mcp, [GitHub](https://github.com/tin-computer/tin)) usable for GTM/repo scans during build (paid Growth credits are post-event); CodeCrafters and Vishnu Murthy Foundation are prize/mission sponsors.
Tournament cut (20 → 10 → 4): Generated 20 multi-sponsor ideas (≥4 per track), attacked the Top 10 as harsh judges, and dropped 6 where Kariaa/Linear felt forced or scope was brittle (AgentGate, PayParity Watch, BountyRouter, TradeBridge, CompLens, GhostBoard).
1. BaitBlock · AI + Cybersecurity · 57.5 / 60
Pitch. Verify suspicious recruiter offers and take-home coding-test repos with deterministic malware and pay forensics before a developer runs npm install, then route repeat campaigns to a Linear security triage agent.
User & problem. CS students, junior devs, and university career/security teams face two surging threats: FTC job-scam losses jumped from $90M (2020) to $501M (2024) ([FTC](https://consumer.ftc.gov/all-scams/job-scams)), and North Korea's Contagious Interview ([MITRE G1052](https://attack.mitre.org/groups/G1052/)) fake coding-test campaign compromised 30,000+ devices across 100+ countries and stole ~$10.71M from 7,000+ wallets ([Brandefense](https://brandefense.io/odin-research/what-is/contagious-interview/)). Socket found 338+ malicious npm packages (50,000+ downloads) ([Socket.dev](https://socket.dev/blog/north-korea-contagious-interview-campaign-338-malicious-npm-packages)), and Apiiro found 54 of 71 active lures trigger on npm start/npm test ([Apiiro](https://apiiro.com/blog/north-korean-hackers-keylogger-database)).
How it works. A user submits a recruiter message/screenshot plus a take-home GitHub/GitLab URL (never executed locally). Static code inspects .vscode/tasks.json, package.json hooks, git hooks, obfuscated AST/entropy loaders, npm package age, and RDAP domain age. Kariaa MCP runs check_job_post (quoted scam signs), estimate_pay (salary-bait ratio), and search_jobs (employer existence). Adaption parses offer screenshots (qwen3.5-397b), checks a MITRE G1052/IoC file_search index, and runs an AutoScientist <10B lure classifier behind a code-enforced evidence filter that drops uncited flags. Momen stores the hashed Threat Graph and triggers an Actionflow on high-risk hits to open a Linear SOC incident with SLA timers, where a Native Linear Agent clusters multi-student campaigns and drafts a GitHub/npm abuse packet for human approval.
First 20 seconds. A realistic recruiter DM links a take-home repo; cursor pauses over npm install ("30,000+ devs hit this way"). Paste URL into BaitBlock → parallel bars highlight a space-padded .vscode/tasks.json shell payload, Kariaa scam/pay-anomaly flags, and MITRE G1052 citations → split-screen shows @BaitBlock-Agent opening a clustered Linear SOC ticket.
Comparables. Socket.dev scans npm packages in CI/CD without checking recruiter messages, salary bait, IDE auto-run tasks, or campus SOC campaigns. SecondLook (Oct 2026 Cybersecurity winner, [Devpost](https://devpost.com/software/second-look-xm0s2b)) triaged consumer scam emails/SMS; BaitBlock keeps its code-enforced evidence filter while targeting the developer take-home-repo supply chain with AutoScientist and a Linear Agent.
Split. Parth: static AST/VSCode/npm/RDAP scanner + safe synthetic lure benchmark (60 fixtures). Siddharth: Adaption file_search, AutoScientist <10B fine-tune, evidence filter, precision/recall eval. Yash: Momen Threat Graph/Actionflows, Kariaa MCP, Linear SOC Agent, ProjectAAL UI & CleanShot video.
Biggest risk. Hosting live malware violates rules/ToS. Mitigation: use strictly defanged synthetic lure repos (benign echo payloads mimicking real .vscode/hook patterns) inspected via read-only GitHub API archives.
Scores. Impact 10 · Tech 9.5 · Innovation 9.5 · Execution 9.0 · Presentation 9.5 · Sponsor Depth 10 = 57.5 / 60.
2. SafeCorridor · AI for Social Good · 56.5 / 60
Pitch. Turn phone photos of overseas job contracts or WhatsApp offers into multilingual ILO forced-labor and wage-equity risk receipts, routing severe cases to a legal-aid Linear triage agent.
User & problem. Migrant workers (scoped to 2 corridors: India→Gulf and SEA→Gulf/EU) and understaffed anti-trafficking legal-aid clinics. Globally, 27.6 million people face forced labor generating $236B/year in illegal profits, and migrant workers face 3x higher risk ([ILO](https://www.ilo.org/topics-and-sectors/forced-labour-modern-slavery-and-trafficking-persons/data-and-research-forced-labour)), often trapped by predatory recruitment fees ([ILO Recruitment Fees](https://www.google.com/search?q=https://www.ilo.org/sites/default-files/2024-12/Brochure_Recuitment_fees_web.pdf&authuser=1)).
How it works. Workers upload a photo of a paper contract or broker WhatsApp screenshot. Adaption multimodal (qwen-SEA-LION-v5-397b-a17b-plus / qwen3.5-397b) extracts wages, fees, and clauses with exact quoted spans. Kariaa MCP runs estimate_pay (destination wage benchmark), check_job_post, and search_jobs (zero-fee alternatives); code computes deterministic wage-vs-statutory-minimum and wage-vs-market ratios. Adaption's file_search (indexed with the ILO 11 Forced Labour Indicators ([ILO](https://www.ilo.org/topics-and-sectors/forced-labour-modern-slavery-and-trafficking-persons)) and 2-corridor fee/wage statutes, hallucination_mitigation: True) + an AutoScientist ILO-clause classifier + Adaptive Data localization output a native-language risk receipt (strictly decision support, never legal advice, with Uncertain abstention). Momen powers an anonymized Recruitment-Agency Risk Map and Actionflows that escalate severe red lines (passport custody, illegal fees) to a Linear legal-aid queue, where a Native Linear Agent clusters repeat brokers and drafts bilingual paralegal briefs.
First 20 seconds. Snap a photo of a dense English/Arabic hospitality contract demanding a broker fee and passport deposit [Assumption: demo fixture]. SafeCorridor outputs a Telugu/English receipt highlighting ILO Indicator #6 (Identity Document Retention) and a Kariaa pay-gap bar, then escalates to an NGO Linear ticket where @SafeCorridor-Agent links 2 prior complaints against the same broker license.
Comparables. Just Good Work ([justgood.work](https://justgood.work/)) provides static offline rights guides, not per-contract multimodal auditing against live pay data and NGO case clustering. Combines PayZen's (3rd place, [GitHub](https://github.com/alizahh-7/PayZen)) non-accusatory receipt discipline with AquaPulse's community map, plus multilingual localization and Linear NGO triage.
Split. Parth: 2-corridor ILO/statutory dataset + 50 synthetic contract fixtures + OCR quality checks. Siddharth: Adaption multimodal extraction, file_search, datasets.localize, AutoScientist classifier & citation filter. Yash: Momen agency risk map/Actionflows, Kariaa MCP, Linear NGO Agent, PWA & CleanShot video.
Biggest risk. Hallucinated legal advice or blurry phone photos. Mitigation: hard-scope to 2 corridors with primary ILO PDFs, enforce code-level quote+rule verification, run contrast/OCR retake checks, and display a clear non-legal-advice triage disclaimer.
Scores. Impact 10 · Tech 9.0 · Innovation 9.0 · Execution 8.5 · Presentation 10 · Sponsor Depth 10 = 56.5 / 60.
3. ProofPath · AI + Education · 55.0 / 60
Pitch. Audit college syllabi against live regional hiring demand, convert verified skill gaps into Linear engineering sprints reviewed by a fine-tuned rubric agent, and connect graduates to scam-checked paid micro-tasks.
User & problem. Placement cells/faculty at Tier-2/3 colleges and polytechnics, plus first-gen engineering students. The India Skills Report 2026 found 56.35% graduate employability, dropping to 45.95% (ITI) and 32.92% (polytechnic), while 92.8% of students seek practical project exposure ([Insights on India](https://www.insightsonindia.com/2025/11/14/the-india-skills-report-2026/), [RAYSolute](https://www.raysolute.com/india-employability-gap-2026.html)); PLFS 2025 put graduate unemployment at 11.2% (3.6x the national rate) ([RAYSolute](https://www.raysolute.com/india-employability-gap-2026.html)).
How it works. Upload a syllabus PDF and pick a target role + city. Kariaa MCP pulls live postings (search_jobs/get_job), strips scam internships (check_job_post), and benchmarks pay premiums (estimate_pay). Adaption parses syllabus competencies, indexes live JDs in file_search, and localizes gap specs into regional languages (datasets.localize); deterministic code computes exact coverage gaps and pay deltas (explicitly flagging small sample sizes n < 5). One click generates a 2-week Linear capstone sprint; when students link a PR, a Native Linear Agent runs CI tests + an AutoScientist rubric grader (Verified / Gap Found / Uncertain — Faculty Review). Momen records verified credentials in an Institutional Drift Dashboard and Student Skill Ledger, unlocking matching Kariaa paid_tasks.
First 20 seconds. Drop a public university CS syllabus PDF for "Junior Backend Engineer — Hyderabad". Live Kariaa data strips 2 scam listings and renders a Curriculum-Drift Heatmap showing missing Docker/GraphQL skills and stated pay gaps [Assumption: live runtime calculation], toggles to Telugu, spawns 4 Linear sprint issues, and shows @ProofPath-Agent verifying a PR to unlock paid tasks.
Comparables. Lightcast ([lightcast.io](https://lightcast.io/use-cases/curriculum-design-alignment)) sells static enterprise gap reports to provosts without student sprints, code-artifact grading, or paid-work matching. Unlike StudyMate (tutoring), ProofPath applies Lead Time's ([Devpost](https://devpost.com/software/lead-time)) external market-feasibility loop and AMR Lens's honest-uncertainty grading to higher education.
Split. Parth: Kariaa regional job/scam/pay ingestion + public syllabus fixtures (3 colleges) + CI test runner. Siddharth: Adaption syllabus/JD file_search, localization, AutoScientist rubric grader & eval. Yash: Momen Skill Ledger/dashboard, Linear sprint generator & reviewer Agent, UI & CleanShot video.
Biggest risk. Sparse salary disclosures in niche cities making pay-premium bars noisy. Mitigation: deterministically show sample size n and fall back to national/remote bands whenever n < 5, plus keep a dated public replay cache if live search rate-limits.
Scores. Impact 9.5 · Tech 9.0 · Innovation 8.5 · Execution 8.5 · Presentation 9.5 · Sponsor Depth 10 = 55.0 / 60.
4. ScopeGuard · Open Innovation · 54.5 / 60
Pitch. A scam-proof freelance and student-agency OS that vets paid gigs via Kariaa, locks briefs into contract-bound Linear sprints, catches out-of-scope client creep live via a Linear agent, and generates one-click Momen change orders.
User & problem. Student freelancers and small student dev agencies. 76.4M Americans freelanced in 2024 (46% of workforce) and Indian gig hiring grew ~38% ([Client Paper Co.](https://www.clientpaper.co/statistics), [India Skills Report 2026](https://www.insightsonindia.com/2025/11/14/the-india-skills-report-2026/)), yet 40% of 2024 FTC job-scam reports were task scams, only 28% of freelancers use written contracts, 71% struggled to collect pay (losing ~$6,000/yr / ~13% of income), and 29% of invoices arrive late ([Client Paper Co. citing FTC/Upwork/Freelancers Union/Bonsai](https://www.clientpaper.co/statistics)).
How it works. Browse gigs via Kariaa search_jobs(kind: "paid_tasks") or paste a client brief; Kariaa MCP runs check_job_post and estimate_pay to flag scams and underpriced offers. Adaption converts the brief/PDF into an indexed Scope-of-Work (file_search) with explicit exclusions and pushes a milestone-budgeted Linear project. When a client adds a Linear comment/issue, an HMAC webhook triggers an AutoScientist 3-class scope-drift classifier (In-Scope, Ambiguous, Out-of-Scope); our Native Linear Agent quotes the violated SOW clause, calculates the deterministic hour/rate delta, and drafts a linked Change-Order sub-issue (held for freelancer approval). Momen hosts the margin tracker and one-click Client Change-Order Approval Portal; on milestone close, Tin Computer's open-source MCP turns the shipped repo into a portfolio case study/GTM plan.
First 20 seconds. Paste an underpriced e-commerce brief [Assumption: demo fixture] → Kariaa flags a 35% rate gap and locks a 5-ticket Linear sprint. Client comments "also add Apple Pay + affiliate referrals" → @ScopeGuard-Agent replies in 4s quoting SOW Clause 2.4 with a deterministic cost delta → one click opens a clean Momen Client Change-Order approval page.
Comparables. Bonsai and Client Paper Co. create static PDFs disconnected from dev tickets. Applies IdeaForge's ([Devpost](https://devpost.com/software/ideaforge-vph18o)) provenance-and-tension tracking directly to live Linear sprints and contractual scope diffs.
Split. Parth: Kariaa paid_tasks/rate ingestion + 50 synthetic SOW/scope-creep comment fixtures + Tin OS MCP runner. Siddharth: Adaption RFP-to-SOW extractor, file_search, AutoScientist 3-class creep classifier & eval. Yash: Linear webhooks/Agent, Momen margin & client approval portal, UI & CleanShot video.
Biggest risk. False-positive creep alerts on valid bug fixes alienating clients. Mitigation: 3-class taxonomy with explicit In-Scope / Bug Fix class and freelancer-approval-first draft mode before anything posts to the client portal.
Scores. Impact 9.0 · Tech 8.5 · Innovation 9.0 · Execution 9.0 · Presentation 9.0 · Sponsor Depth 10 = 54.5 / 60.
Sponsor Roles Across All 12 Sponsors
Sponsor
Role Type
BaitBlock
SafeCorridor
ProofPath
ScopeGuard
Adaption
Runtime Core
Multimodal offer OCR, MITRE file_search, Remote MCP, AutoScientist <10B lure model
Multimodal contract OCR, ILO file_search, 242-lang localization, AutoScientist ILO model
Syllabus/JD file_search, regional localization, AutoScientist PR rubric grader
RFP-to-SOW file_search, Remote MCP, AutoScientist 3-class scope-creep model
Momen
Runtime Core
Auth, Threat Graph DB, GraphQL Subscriptions, scan/escalation Actionflows
Mobile PWA BaaS, anonymized Agency Risk Map, wage-ratio & NGO Actionflows
Institutional Drift Dashboard, Verified Skill Ledger, scheduled drift Actionflows
Multi-tenant studio DB, live margin Subscriptions, Client Change-Order Portal
Linear
Runtime Core
SOC incident tickets, SLA webhooks, Native Agent clustering campaigns
Legal-aid triage desk, urgent SLA webhooks, Native Agent clustering brokers
Capstone Agile sprints, Native Agent reviewing student PRs in-thread
Contract-bound sprints, comment webhooks, Native Agent catching scope creep
Kariaa
Runtime Core
check_job_post, estimate_pay (salary bait), search_jobs (role verify)
estimate_pay (destination wage), check_job_post, search_jobs (safe roles)
Live regional search_jobs/get_job, check_job_post, estimate_pay, paid_tasks
paid_tasks discovery, check_job_post, estimate_pay, optional apply/submit
Tin Computer
Open-Source MCP (Build) + Post-Event Perk
Open-source MCP campus-adoption GTM plan in repo
Open-source MCP NGO-outreach GTM plan in repo
Open-source MCP placement-cell GTM plan in repo
Open-source MCP post-milestone portfolio case-study/GTM action
DevSwarm
Build-Time
Parallel branch-isolated agents across scanner, backend & UI
Parallel branch-isolated agents across ML, backend & PWA
Parallel branch-isolated agents across ingestion, ML & UI
Parallel branch-isolated agents across SOW ML, Linear & portal
Fulminare
Build / Research / QA
Overnight IoC dataset prep, synthetic repo QA, pitch brief
Overnight ILO/corridor statute dataset prep, multilingual QA
Overnight public syllabus gathering, rubric QA
Overnight synthetic RFP/SOW/creep thread prep & QA
ProjectAAL
Build-Time
Scaffold Threat Portal & forensic diff viewer UI
Scaffold mobile contract-overlay & Agency Risk Map UI
Scaffold Faculty Heatmap & Skill Ledger UI
Scaffold Freelancer Studio & Client Change-Order UI
NordVPN
Dev / Testing
Safe WHOIS/recruiter-domain checks & geo-varied testing
Corridor registry access & geo-varied job-board testing
Geo-varied regional job-market testing
International freelance rate testing
CleanShot
Presentation
Studio Mode zoomed ≤3-min demo & annotated evidence cards
Split-screen worker receipt + NGO Linear demo
Heatmap + Linear Agent PR review walkthrough
Live Linear comment → change-order demo
CodeCrafters
Prize Only
No runtime integration (prize sponsor; concept inspiration)
No runtime integration (prize sponsor)
No runtime integration (prize sponsor; concept inspiration)
No runtime integration (prize sponsor)
Vishnu Murthy Foundation
Prize / Mission
Prize sponsor ($93 1st-place cash); student workforce safety
Prize sponsor; strongest Social Good / youth & migrant alignment
Prize sponsor; direct higher-ed & first-gen student alignment
Prize sponsor; safe student economic self-sufficiency[cite: 1]
Recommendation & Day-1 Kickoff Gate
Lock #1 (BaitBlock) for the highest overall win odds: deterministic AST/VSCode/npm forensics + Kariaa + AutoScientist + Linear SOC Agent directly hits the December 2026 Contagious Interview wave and maximizes Technical Implementation & Sponsor Depth.
Lock #2 (SafeCorridor) if your team prioritizes Social Good emotional impact and Vishnu Murthy Foundation mission alignment.
Kickoff Gate (Day 1, Dec 20–21): Before building any secondary screen, prove one end-to-end vertical slice—1 live Kariaa MCP call + 1 code-verified Adaption cited result + 1 Momen write/Actionflow + 1 live Linear Agent ticket—and reserve Day 7 exclusively for fixture benchmarks (precision/recall vs. simple baseline), failure-path checks, and CleanShot recording [Assumption: team scheduling plan].
