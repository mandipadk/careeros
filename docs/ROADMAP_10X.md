# Career OS — the 10x Roadmap

> Goal: turn Career OS from a cold-email CRM into an **autonomous job-search operating
> system** that maximizes _shots on goal × quality per shot × follow-through_ across every
> channel, while costing you ~10 focused minutes a day. Built for one user, run locally,
> Next.js + Flask + SQLite + Claude (Anthropic or Vertex) + Gmail.

## The strategic insight

The current tool nails **one channel** (cold email to startups) and **one stage** (initial
outreach). But landing a job in a brutal 2026 market is a funnel problem across **many
channels and stages**:

1. **Volume** — more high-quality, relevant touches per day.
2. **Speed** — the first qualified applicants to a fresh req get seen; latency kills.
3. **Referrals** — by far the highest-conversion channel; a warm intro beats 50 cold applies.
4. **Tailoring** — a resume + message tuned to the specific role/company converts multiples higher.
5. **Persistence** — most replies come from follow-ups, not the first touch.
6. **Readiness** — once you get the call, you have to close it.

Every pillar below attacks one of these levers. The meta-feature (Pillar 7, **The Daily
Run**) ties them into a single daily ritual so the whole machine runs in minutes.

---

## Research findings that shape the design (validated May 2026)

- **True one-click *auto-submit* to ATS is not feasible** for an outside applicant.
  Greenhouse's application POST requires the company's private API key (HTTP Basic Auth);
  Ashby's `applicationForm.submit` needs `candidatesWrite` permission; Lever has no public
  submit. **So "Apply" = prepare a complete tailored packet + deep-link to the real apply
  page**, not robo-submit. ([Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html), [Ashby submit](https://developers.ashbyhq.com/reference/applicationformsubmit))
- **But** Greenhouse's public job board API _does_ return each role's **actual application
  questions** (`GET …/jobs/{id}?questions=true`) — so we can pre-write the candidate's
  answers to the exact questions a role will ask. Huge time-saver.
- **The app can do its own live web research** via Anthropic's server-side `web_search`
  tool ($10/1k searches) — powers company/role dossiers, recent-news, tech-stack, and
  people lookups without a separate search provider. ([Anthropic web search](https://www.anthropic.com/news/web-search-api)) (Caveat: on the Vertex provider, prefer the Anthropic provider for research features or degrade gracefully.)
- **Gmail sending is rate-limited and deliverability-sensitive** — cold volume must be
  capped (~20–40/day, ramped), plain-text, and spam-word-lint'd to avoid getting flagged.

---

## The nine pillars

### Pillar 1 — Own the "Apply" half: roles as first-class Opportunities
**Problem:** we ingest open roles (ATS) but only as company-level prospects; the actual
*apply* workflow is missing.
**Build:**
- Promote `job_postings` into a first-class **Opportunity** workflow (role-level pipeline
  parallel to the company pipeline): `discovered → matched → packet_ready → applied → screen → onsite → offer/closed`.
- Per opportunity, generate an **application packet**: tailored résumé variant (Pillar 2),
  tailored cover letter, and **pre-written answers to the role's real questions** (fetch
  Greenhouse questions via the board API; for Lever/Ashby, the standard set + JD-derived).
- **One-click Prepare** → packet; **Apply** → opens the real apply URL with everything ready
  to paste, logs the application, advances the opportunity. (Honest: assisted, not robo-submit.)
- ATS **match report**: keyword/skill overlap between the JD and the master résumé, with the
  exact missing keywords to address.

**Data:** new `opportunities` table (role_id→job_posting, company_id, status, match_score,
packet_id, applied_at); `application_packets` (resume_variant, cover_letter, answers JSON).
**API:** `/opportunities`, `/opportunities/:id/prepare`, `/opportunities/:id/apply`, `/opportunities/:id/match`.

### Pillar 2 — Résumé intelligence
**Problem:** the profile is a static blob; applications aren't tailored.
**Build:**
- Import the real résumé (you have `Job Offers/resume.tex` + `resume.pdf`); parse into a
  **structured master résumé** (experiences, bullets, skills, education) Claude can recombine.
- Per role: **ATS match score + gap report**, auto-tailored bullet selection/rewrite to mirror
  the JD's language (truthfully — only reorder/rephrase real bullets), and a one-page tailored
  variant. Cover-letter generation grounded in master résumé + JD + company dossier.
- **Stretch:** compile a tailored PDF from the `.tex` template per application (the template
  already exists), so each apply gets a role-specific PDF.

**Data:** `resume_master` (structured JSON), `resume_variants` (per opportunity).
**Services:** `resume.py` (parse, match, tailor), reuses `claude.py`.

### Pillar 3 — Referral & warm-path engine (highest-leverage channel)
**Problem:** referrals convert far better than cold applies/emails, and we don't pursue them.
**Build:**
- For each target company, **find people**: GitHub org members (already wired in
  `email_finder.try_github`), team/about pages, and — if you connect them — **USM alumni**
  and mutual connections. Rank by "askability" (recent, relevant, reachable).
- **Draft referral-request messages** (warm, specific, easy-to-forward) and track "referral
  asked / referral secured" as touch types feeding the pipeline.
- A **"warm path finder"**: given a company, surface the strongest route in (alumni → 2nd
  degree → cold founder), so you always take the warmest available path first.

**Data:** extend `contacts` with `relationship` (alumni/2nd-degree/employee/founder) and
`channel`; `referral_requests` table.

### Pillar 4 — Multi-step, multi-channel sequences + deliverability safety
**Problem:** a single +6-day follow-up leaves most replies on the table; one channel limits reach; uncapped Gmail risks the account.
**Build:**
- **Sequences:** configurable cadences (e.g. day 0 email → day 3 LinkedIn touch → day 7
  follow-up → day 14 break-up), **auto-paused on reply**, replacing the single FollowUp.
- **Multi-channel:** email (live) + **LinkedIn/X message drafts** to copy-send, tracked as
  touches per contact across channels.
- **A/B subjects** with reply-rate tracking; **best-time-to-send** hints.
- **Deliverability guardrails:** per-day send cap (ramped warmup), **spam-word linter** on
  drafts, plain-text enforcement, and a clear daily "sending budget" meter.

**Data:** `sequences`, `sequence_steps`, `touches` (channel, step, status); settings for caps.
**Scheduler:** generalize `process_due_follow_ups` into a sequence-step runner.

### Pillar 5 — Company & role intelligence dossiers (live web research)
**Problem:** great outreach and interviews need current, specific context we don't have.
**Build:**
- One-click **dossier** per company/role via Anthropic `web_search`: what they do, **recent
  funding/news** (just-raised companies are hiring), **tech stack** (from JD + StackShare +
  GitHub), key people, recent launches/blog, and **tailored talking points** mapping your
  projects → their needs.
- Dossiers **feed everything**: sharper emails (Pillar 4), better fit scoring (richer than
  tagline-only), and interview prep (Pillar 9). Cached per company, refreshed on demand.

**Data:** `dossiers` (company_id, sections JSON, sources JSON, refreshed_at).
**Service:** `research.py` (Claude + web_search tool), with graceful no-key fallback.

### Pillar 6 — Reply intelligence & autopilot scheduling
**Problem:** replies need fast, correct handling; threads get dropped; scheduling is manual.
**Build:**
- Classify every reply: **interested / wants-to-schedule / wants-résumé / referral-offer /
  decline / auto-reply/OOO** (extends the current sentiment tag).
- **Auto-draft the right response** per class; when they ask to schedule, **propose calendar
  slots** (Google Calendar integration) and on "send me your résumé," **auto-attach** the
  best variant. Auto-advance the pipeline; never leave a thread unanswered.

**Data:** extend `replies` with `intent`; optional `calendar` settings + Calendar scope on Gmail OAuth.

### Pillar 7 — The Daily Run (the momentum engine) ⭐
**Problem:** consistency is everything and manual orchestration is friction.
**Build:**
- **One button: "Run my hunt."** It (a) discovers new roles + companies across all sources,
  (b) scores + builds dossiers for the best, (c) drafts the day's outreach batch + application
  packets, (d) surfaces due sequence steps and unhandled replies — then queues **everything
  for one-click approve/send** on a single review screen.
- A **daily target** (e.g. 10 quality touches) with **streaks** and a progress meter. This is
  the "run your entire job search in 10 minutes a day" experience that makes the tool sticky.
- Optional: a scheduled morning auto-run (APScheduler) that has the batch ready when you wake.

**Builds on:** the existing jobs/SSE infra and scheduler; mostly orchestration + one screen.

### Pillar 8 — Analytics that coach
**Problem:** analytics describe; they don't advise.
**Build:** which **angle/project/template/subject/channel** converts, which **company
stage/type** responds, optimal send time — turned into **concrete recommendations**
("eval-infra angle → 3× reply rate; lead with it"; "Tue 8am sends reply 2× more"). Experiment
tracking so every week the machine gets smarter.

### Pillar 9 — Interview command center
**Problem:** prep is shallow and ends at "questions to ask."
**Build:** dossier-driven prep, behavioral + technical **question banks**, **mock-interview
practice with Claude** (it asks, you answer, it critiques), **auto thank-you notes** after
each round, calendar-integrated reminders, and an **offer tracker/comparator**.

---

## Recommended build sequence (phased, each phase ships value)

| Phase | Pillars | Why first | Rough effort |
|------|---------|-----------|--------------|
| **A. Apply engine** ✅ SHIPPED | 1 + 2 | Doubles your channels (apply, not just cold email) and is where the volume of *real open roles* you just unlocked (76 boards) becomes actionable. Résumé tailoring lifts every application. | Large |
| **B. Daily Run** ✅ SHIPPED | 7 | The habit layer that makes everything else get used daily. High stickiness, builds on existing jobs/scheduler infra. | Medium |
| **C. Dossiers + smarter scoring** ✅ SHIPPED | 5 | Makes outreach, scoring, and interviews all sharper; relatively isolated service. | Medium |
| **D. Sequences + deliverability** ✅ SHIPPED | 4 | Captures the replies you're currently leaving on the table; protects the Gmail account as volume grows. | Medium |
| **E. Referrals** ✅ SHIPPED | 3 | Highest-conversion channel; depends on people-finding from earlier phases. | Medium |
| **F. Reply autopilot + scheduling** ✅ SHIPPED | 6 | Removes the last manual friction once volume is high. | Medium |
| **G. Coaching analytics + interview center** ✅ SHIPPED | 8 + 9 | Optimization + closing; most valuable once there's data and live interviews. | Medium |

> **All nine pillars now shipped — plus both optional deepenings:**
> - **Google Calendar scheduling** ✅ — Reply Studio finds your free slots (freebusy) and sends
>   calendar invites with a Meet link to schedule-intent replies. (Requires re-running `make gmail-auth`
>   once for the calendar scope; degrades gracefully until then.)
> - **Tailored résumé PDF** ✅ — every Opportunity and the master résumé export a clean one-page PDF
>   via reportlab (pure Python, no LaTeX/system deps). Download from the Apply drawer and Settings.

**My recommendation: start with Phase A (the Apply engine).** You just turned on 76 job
boards pulling hundreds of real SWE/intern roles — right now there's no workflow to act on
them beyond cold-emailing the company. Phase A turns each into a tailored, ready-to-submit
application with a match report, which is the single biggest unlock for shots-on-goal today.

## Guardrails (carried from the current build)
- **Irreversible actions stay behind explicit confirmation** (sending, "applied"); no silent robo-submit.
- **Everything degrades gracefully without keys** (AI fallbacks, no-Gmail states).
- **Honest capability claims** — "assisted apply," not "auto-apply."
- **Deliverability first** — caps + linting before we scale send volume.
