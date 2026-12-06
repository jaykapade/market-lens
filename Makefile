# IPO Checker shortcuts. Run `make help` for the list.
# Recipes only use `cd dir && command`, so they work from cmd, PowerShell and Git Bash.

# Backend CLI entry point.
CLI = cd backend && uv run python -m src.main
# Optional flags: RESEARCH=1 adds AI research, DRY=1 validates without sending email.
FLAGS = $(if $(RESEARCH),--research) $(if $(DRY),--dry-run)
# IPO id for `make ipo-research` (override with ID=3).
ID ?= 1
# Stock screener options (all optional):
#   SYMBOLS="TCS INFY"  LIMIT=200  MAX_AGE=0  PRESET=quality
#   WHERE="roce>=15 pe<=25" (space-separated, no spaces inside a condition)  SORT=roce  ORDER=asc
STOCK_REFRESH = $(if $(SYMBOLS),--symbols $(SYMBOLS)) $(if $(LIMIT),--limit $(LIMIT)) 	$(if $(MAX_AGE),--max-age $(MAX_AGE))
STOCK_SCREEN = $(if $(PRESET),--preset $(PRESET)) $(foreach w,$(WHERE),--where "$(w)") 	$(if $(SORT),--sort $(SORT)) $(if $(ORDER),--order $(ORDER)) $(if $(LIMIT),--limit $(LIMIT))

.PHONY: help install dev api web ipo-scrape ipo-analyze ipo-report ipo-run ipo-research ipo-research-all \
	ipo-notify ipo-schedule stocks-run stocks-universe stocks-refresh stocks-prices stocks-screener stocks-research stocks-recompute stocks-screen 	stocks-setup stocks-presets test lint typecheck build check

# Print this list of shortcuts.
help:
	@echo Setup:    make install
	@echo Dev:      make dev (API + frontend), make api, make web
	@echo IPOs:     make ipo-run (scrape to email), make ipo-scrape, make ipo-analyze, make ipo-report
	@echo IPO AI:   make ipo-research ID=3, make ipo-research-all
	@echo Subs:     make ipo-notify (digest; with RESEARCH=1 the full report + PDF)
	@echo Daily:    make ipo-schedule (the scheduled IPO job)
	@echo Stocks:   make stocks-run (refresh, picks, email you; RESEARCH=1 adds AI, DRY=1 sends nothing, NOREFRESH=1)
	@echo           make stocks-setup (first run), make stocks-universe, make stocks-refresh, make stocks-prices,
	@echo           make stocks-screener (Screener.in shortlist, personal, needs SCREENER_ENABLED=true)
	@echo           make stocks-research SYMBOLS=TCS (AI; default top 3 of the shortlist; NOWEB=1 skips web search)
	@echo           make stocks-recompute, make stocks-screen PRESET=quality, make stocks-presets
	@echo           options: SYMBOLS="TCS INFY" LIMIT=200 MAX_AGE=0 WHERE="roce>=15 pe<=25" SORT=roce ORDER=asc
	@echo Checks:   make test, make lint, make typecheck, make build, make check (all)
	@echo Flags:    RESEARCH=1 adds AI research to ipo-run/ipo-report/ipo-notify/stocks-run, DRY=1 sends nothing

# Create the backend venv, install Python deps, then install frontend packages.
install:
	cd backend && uv venv --allow-existing && uv pip install -r requirements-dev.txt
	cd frontend && pnpm install

# Run API and frontend together in one terminal; Ctrl+C stops both.
dev:
	$(MAKE) -j2 api web

# Start the FastAPI backend on :8000 with auto-reload.
api:
	$(CLI) serve --reload

# Start the Next.js dev server on :3000.
web:
	cd frontend && pnpm dev

# Fetch open IPOs and today's GMP from every source into SQLite.
ipo-scrape:
	$(CLI) scrape

# Screen IPOs by latest GMP, score them and store the analysis.
ipo-analyze:
	$(CLI) analyze

# Analyse and write a PDF report to backend/reports/ (no email).
ipo-report:
	$(CLI) report $(FLAGS)

# Full pipeline: scrape, analyse, PDF, then email it (RESEARCH=1 adds AI, DRY=1 skips sending).
ipo-run:
	$(CLI) run --email $(FLAGS)

# AI research for one IPO (ID=<id>, default 1).
ipo-research:
	$(CLI) research $(ID)

# AI research for every open IPO, one after another.
ipo-research-all:
	$(CLI) research --all-open

# Email the daily digest to subscribers (RESEARCH=1 sends the full report + PDF).
ipo-notify:
	$(CLI) notify $(FLAGS)

# Run the daily scheduled job by hand: run --research --email, then notify (DRY=1 sends nothing).
ipo-schedule:
	cd backend && powershell -NoProfile -ExecutionPolicy Bypass -File scripts/scheduled-run.ps1 $(if $(DRY),-DryRun)

# Daily stock job: statements for up to 400 stale stocks, every price in bulk, then the best
# picks emailed to EMAIL_TO only (about 20-25 minutes plus AI research).
# RESEARCH=1 adds AI research for the top picks, DRY=1 sends nothing, NOREFRESH=1 skips the data refresh.
stocks-run:
	$(CLI) stocks run --email $(if $(RESEARCH),--research) $(if $(DRY),--dry-run) $(if $(NOREFRESH),--no-refresh)

# Import or update the NSE stock list (EQ + BE series, ~2,600 symbols).
stocks-universe:
	$(CLI) stocks universe

# Fetch Yahoo statements for stocks older than a week (SYMBOLS, LIMIT, MAX_AGE=0 to force).
# All ~2,600 take 2-3 hours; Ctrl+C is safe and the next run continues.
stocks-refresh:
	$(CLI) stocks refresh $(STOCK_REFRESH)

# Bulk-update every stored stock's price, P/E, market cap and returns (3-4 minutes).
stocks-prices:
	$(CLI) stocks prices $(if $(SYMBOLS),--symbols $(SYMBOLS))

# Personal Screener.in fetch for the shortlist (stocks passing our presets; LIMIT, SYMBOLS, MAX_AGE).
# Off unless SCREENER_ENABLED=true in backend/.env.local; ~4 s per page, refetched weekly.
stocks-screener:
	$(CLI) stocks screener $(STOCK_REFRESH)

# AI research: our numbers first, web search only for the gaps (SYMBOLS, else top LIMIT=3 of the shortlist; NOWEB=1).
stocks-research:
	$(CLI) stocks research $(if $(SYMBOLS),--symbols $(SYMBOLS)) $(if $(LIMIT),--limit $(LIMIT)) $(if $(NOWEB),--no-web)

# Re-derive every stock's ratios from stored data after a formula change (no network).
stocks-recompute:
	$(CLI) stocks refresh --recompute

# Print matching stocks (PRESET, WHERE, SORT, ORDER, LIMIT rows; default 30).
stocks-screen:
	$(CLI) stocks screen $(STOCK_SCREEN)

# First run: import the list, then fetch a first batch (LIMIT, default 200) so the screener has data.
stocks-setup: stocks-universe
	$(CLI) stocks refresh --limit $(or $(LIMIT),200)

# Print every preset screen in turn, 10 rows each.
stocks-presets:
	$(foreach p,quality value growth garp dividend debt_free momentum,$(MAKE) --no-print-directory stocks-screen PRESET=$(p) LIMIT=10 &&) cd .

# Backend test suite (offline).
test:
	cd backend && uv run pytest -q

# Ruff on the backend, ESLint on the frontend.
lint:
	cd backend && uv run ruff check src tests
	cd frontend && pnpm lint

# TypeScript type check for the frontend.
typecheck:
	cd frontend && pnpm exec tsc --noEmit

# Production build of the frontend.
build:
	cd frontend && pnpm build

# Tests, lint and type check in one go.
check: test lint typecheck
