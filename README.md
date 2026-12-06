# Market Lens

A personal research tool for Indian IPOs and NSE stocks.

- **IPO tracker:** scrapes grey-market premium (GMP) and issue data into
  SQLite, screens and scores IPOs with transparent rules, and emails a daily
  PDF report.
- **Stock screener:** computes Screener.in-style ratios (ROCE, ROE, D/E,
  PEG, 3-year CAGR…) for every NSE stock, with preset screens, your own
  conditions and saved screens.
- **Top picks:** ranks the stocks that pass the most screens, so AI research
  runs on 5–10 stocks instead of all ~2,600.
- **AI research (optional):** gathers cited facts, reviews them from four
  separate perspectives plus an independent verifier, and shows a verdict
  next to the rule-based numbers, never instead of them. It runs on a local
  model, a cloud API or a Claude subscription.
- **Web app:** a Next.js dashboard (shadcn/ui, light and dark mode) with
  Google sign-in, grounded chat and a daily email you can subscribe to.

> **Not investment advice.** GMP is unofficial and speculative, and Yahoo's
> fundamentals for Indian stocks have gaps. Verify everything against the RHP
> and NSE/BSE filings. AI verdicts are Strong / Watch / Avoid on the
> evidence, not buy or sell calls.

**Demo:** [watch the walkthrough](frontend/public/demo.mp4). The running app
also shows it on the dashboard, under "Watch the demo".

## Quick start

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 20+ and
pnpm.

```bash
make install        # backend venv + frontend packages
make dev            # API on :8000 and app on :3000
make help           # every other shortcut
```

The setup steps:

1. **Env files:** copy `backend/.env.example` to `backend/.env.local` and
   `frontend/.env.example` to `frontend/.env.local`. Set the same `API_TOKEN`
   in both files.
2. **IPO data:** `make ipo-scrape` fetches today's IPOs and GMP.
3. **Stock data:** `make stocks-setup` imports the NSE list and fetches a
   first batch. All ~2,600 stocks take 2–3 hours with `make stocks-refresh`,
   and it is safe to stop and resume.
4. **AI (optional):** set `LLM_ENABLED=true` in `backend/.env.local`. To use
   a Claude subscription, run `claude auth login` once and enable the Claude
   profile.
5. **Sign-in (optional):** add a Google OAuth client to
   `frontend/.env.local`. Browsing works without it; chat, AI research and
   the daily email need it.

On Windows, install make with `winget install ezwinports.make`. Without
make:

```bash
cd backend && uv venv && uv pip install -r requirements-dev.txt
uv run python -m src.main scrape && uv run python -m src.main serve

cd frontend && pnpm install && pnpm dev
```

Checks: `make check` runs the backend tests, lint for both halves and the
frontend type check. `make build` builds the frontend.

## Before deploying

Local use needs none of this.

- Set `SITE_URL` in `backend/.env` to the public frontend address. Email
  unsubscribe links use it.
- Add the deployed callback `https://<domain>/api/auth/callback/google` to
  the Google OAuth client, and set `AUTH_URL` in the frontend env.
- Send email from your own domain: set `EMAIL_FROM` on it and add Mailjet's
  SPF and DKIM records plus a DMARC record. A free-mail sender lands in spam.
- Keep the backend port private; only the frontend server should reach it.
- Any Google account can sign in and spend AI quota; there is no allow-list
  yet.

## Docs

| File | Covers |
| --- | --- |
| [backend/README.md](backend/README.md) | CLI, config, AI providers, research pipeline, scheduling, email, HTTP API, data model |
| [frontend/README.md](frontend/README.md) | Env vars, pages, sign-in, UI and theming, structure |
| [docs/stock-screener.md](docs/stock-screener.md) | Stock screener: make targets, data flow, ratio formulas, presets, top picks, AI research, API, nightly refresh |
| [docs/ipo-research-framework.md](docs/ipo-research-framework.md) | IPO research spec: checklist, formulas, scoring, AI roles, roadmap |
| [docs/tasks.md](docs/tasks.md) | Open work |

## Layout

```text
backend/    Python: scrapers, SQLite, IPO analysis, stock screener, reports, AI layer, FastAPI
frontend/   Next.js 16 app: IPO dashboard, stock screener, AI research, chat
docs/       guides, research spec and open tasks
```
