# Career OS

Your job hunt, automated — local-only. **One click to discover** relevant startups,
**one click to reach out** (find the contact, draft a tailored cold email, send it via
Gmail, schedule the follow-up, and detect replies automatically).

Built as a **Next.js** front end + **Flask/SQLite** back end that run together with a
single `make dev`. Nothing is hosted; everything runs on your machine and your data
stays in one SQLite file.

---

## Quick start

```bash
cp .env.example .env          # then paste your ANTHROPIC_API_KEY (see below)
make install                  # venv + backend deps + frontend deps
make db-init && make db-seed  # create the DB and load your profile/projects/pipeline
make dev                      # runs Flask (:5001) + Next.js (:3000) together
```

Open **http://localhost:3000**. Ctrl-C stops both servers.

> First run shows your existing pipeline (the companies, projects, and drafts migrated
> from the old `Job Offers/career-os.html`). The app works immediately; the AI and Gmail
> features switch on as you add keys below.

---

## Configuration

All secrets live in `.env` / `secrets/` — never in the database, so the SQLite file is
safe to back up or copy.

| Key | Required? | What it unlocks |
|-----|-----------|-----------------|
| `ANTHROPIC_API_KEY` | **Recommended** | AI cold-email drafting, relevance scoring, reply drafting, interview prep. Without it, these fall back to deterministic templates / heuristic scores. |
| `HUNTER_API_KEY` | Optional | Better contact-email discovery (25 free/month). |
| `GITHUB_TOKEN` | Optional | Higher GitHub API limit during contact discovery. |

Edit them in `.env`, or from the **Settings → Integrations** page (which shows live
connection status, the active AI provider, and the model IDs in use). Restart `make dev`
after changing `.env`.

### AI provider: Anthropic API or Vertex AI

Set `AI_PROVIDER` in `.env`:

- **`anthropic`** (default) — uses `ANTHROPIC_API_KEY`.
- **`vertex`** — runs Claude on Google Vertex AI. No API key; authenticate with
  `gcloud auth application-default login`, then set `ANTHROPIC_VERTEX_PROJECT_ID` and
  `CLOUD_ML_REGION` (default `us-east5`). Requires the Claude models to be enabled in
  that Vertex project. **Note:** the Vertex ADC token expires periodically; if AI
  features go quiet (drafts, scoring, tailoring, idea suggestions all fall back to
  defaults), re-run `gcloud auth application-default login`. Every AI feature degrades
  gracefully when the provider is unreachable, so nothing 500s.

### Résumé PDFs (LaTeX)

Résumés render through the polished LaTeX template at `backend/app/templates/resume.tex`
using **tectonic** (a self-contained LaTeX engine). Install it once:

```
brew install tectonic        # macOS; first compile downloads its package bundle
```

The Apply drawer and Settings serve a formatted, role-tailored PDF from your structured
résumé. If no LaTeX engine is found, it falls back to a plain reportlab PDF automatically.

### Writing style

All generated text (emails, answers, cover letters, résumé bullets, dossiers, ideas) is
kept free of em dashes and en dashes, a common AI tell; the app uses commas, semicolons,
or colons instead, and the draft linter flags any that slip in.

### Steering generations + present-day grounding

Every AI call is grounded with today's date and told to treat its training knowledge as
possibly stale, so suggestions reflect the current landscape (for project ideas it is told
that AI tooling has commoditized shallow builds, so it favors genuinely hard, frontier-
relevant work). The main generators take an optional **feedback** box to steer output in
your words: project ideas (Ideas Lab + the Apply drawer), cold emails (Pipeline drawer),
and the application packet (Apply drawer). Regenerating ideas for a company replaces the
prior unsaved set and avoids repeating names, so feedback actually changes the result.

### Choosing models

Models are env-configurable. Sensible defaults apply per provider, or override:

```
MODEL_CHEAP=...   # scoring, email/reply drafting
MODEL_SMART=...   # harder reasoning / ambiguous re-scores
```

Anthropic format is `claude-haiku-4-5-20251001`; Vertex format is `claude-haiku-4-5@20251001`
(use the exact IDs enabled in your Vertex project). The active models are shown on the
Settings page.

### Gmail (for one-click send + automatic reply detection)

One-time setup so the app can send from your Gmail and read replies:

1. Go to the [Google Cloud Console](https://console.cloud.google.com/), create a project,
   and **enable the Gmail API**.
2. **OAuth consent screen** → External → add your own Gmail as a **Test user**.
3. **Credentials → Create credentials → OAuth client ID → Desktop app.** Download the JSON.
4. Save it as `secrets/google_client_secret.json`.
5. Run:
   ```bash
   make gmail-auth
   ```
   A browser opens; approve access. A token is written to `secrets/google_token.json`.

That's it — the **Send via Gmail** buttons are now live and replies are detected
automatically (polled every few minutes).

> **Calendar scheduling:** the OAuth request now also includes Google Calendar scopes. If you
> authorized before this was added, **re-run `make gmail-auth`** once to grant calendar access —
> then Reply Studio can propose your free slots and send calendar invites (with a Meet link) to
> people who want to schedule. Until then, calendar features degrade gracefully and Settings shows
> Calendar as "not connected."

> **Note:** on a *Testing* consent screen, Google expires the refresh token after ~7 days.
> If sending starts failing, just re-run `make gmail-auth`. To make it permanent, publish
> the consent screen to **Production** in the Cloud Console.

**Troubleshooting `Error 400: redirect_uri_mismatch`:** your OAuth client is a *Web
application* type, not *Desktop app*. Desktop clients allow `http://localhost:<any port>`
automatically; Web clients don't. Easiest fix: recreate the client as **Desktop app**
(step 3 above). If you must keep the Web client, set `GMAIL_OAUTH_PORT=8765` in `.env`,
add `http://localhost:8765/` as an Authorized redirect URI on the client in the Cloud
Console, then re-run `make gmail-auth`. (`make gmail-auth` detects a Web client and prints
this guidance.)

**Troubleshooting `Error 403: access_denied` ("app has not completed verification" /
"developer-approved testers"):** your consent screen is in **Testing** status, which only
admits accounts on the test-user list — even your own. Go to **OAuth consent screen →
Audience → Test users**, add your Gmail address, save, and re-run `make gmail-auth`. The
`gmail.send`/`gmail.readonly` scopes are sensitive, so this test-user step is expected for
a personal tool — you don't need Google verification. (Staying in Testing is also why the
refresh token expires ~7 days; publish to Production to make it permanent.)

---

## How it works

- **Discover** (`/discover`) pulls fresh companies/jobs from your enabled sources
  (HN "Who is Hiring", YC, and Lever/Greenhouse/Ashby job boards), dedupes them, and
  scores each one against your profile + projects with Claude (fit score + the best
  project angle to pitch). One click adds a prospect to the pipeline. You can also
  research any single company by name.
- **Apply** (`/opportunities`) is the application engine. Open roles pulled from the
  job-board sources (Greenhouse/Lever/Ashby) become tailorable Opportunities: each gets an
  **ATS match score + strengths/gaps report** against your master résumé, and one click to
  **Prepare** a tailored résumé, a cover letter, and pre-written answers to the role's *actual*
  application questions (fetched from Greenhouse). Download a **tailored résumé PDF** per role, then
  "Open apply page & mark applied" deep-links to the real posting and logs it. Your master résumé
  lives in **Settings → Master résumé** (also downloadable as a PDF).
- **Pipeline** (`/pipeline`) is a Kanban CRM. Drag cards between stages; click a card to
  open the outreach drawer: find the contact email (a 5-strategy cascade — GitHub,
  website scrape, email patterns, Hunter.io, Claude), generate a tailored cold email,
  edit it, and **send via Gmail**. Sending schedules a +6-day follow-up automatically.
- **Today** (`/`) is your computed daily mission list: replies to handle, follow-ups due,
  emails to send, drafts to write — each with a one-click action.
- **Reply Studio** (`/reply`) surfaces replies detected from Gmail and drafts response
  options. **Interview Prep** (`/interview`) generates company-specific questions and
  surfaces your STAR stories. **Analytics** (`/analytics`) tracks the funnel and reply rate.
- **Ideas Lab** (`/ideas`) suggests ambitious, build-in-a-weekend portfolio projects
  tailored to a specific company, each with a ready résumé bullet. "Save as project" turns
  one into a real project that folds into that company's application résumé. Curated
  evergreen ideas live below. The Apply drawer has the same "stand out" generator per role.
- **Settings** (`/settings`) edits your profile/projects (which drive all AI
  personalization), manages discovery sources, and toggles auto-send / follow-up timing.

---

## Make targets

| Command | Description |
|---------|-------------|
| `make install` | Create the venv and install backend + frontend deps |
| `make db-init` | Create the SQLite database and tables |
| `make db-seed` | Load `data/seed/*.json` (idempotent) |
| `make db-reset` | Drop, recreate, and reseed the database |
| `make gmail-auth` | Authorize Gmail (opens a browser) |
| `make dev` | Run both servers together (the main one) |
| `make backend` / `make frontend` | Run just one side |

---

## Layout

```
backend/    Flask app — models, API blueprints, services (email_finder, gmail,
            emailgen, scoring, discovery, sources/*), background jobs + scheduler
frontend/   Next.js App Router — pages, components, lib (api client, SSE hook)
data/       careeros.sqlite + seed JSON
secrets/    Google OAuth client + token (gitignored)
```

The original artifacts live untouched in `Job Offers/` as reference.
