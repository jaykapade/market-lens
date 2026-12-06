# Stock Screener

A Screener.in / Tickertape-style screener for every NSE-listed stock. It lives
next to the IPO tracker and shares its database, API server and frontend. It is
a research aid, not investment advice.

**Design rule.** Our own code computes every ratio from reported statements.
We never copy a provider's ready-made ratio. A value we cannot compute
honestly is left blank (`None`), never 0. A blank value fails every screen
condition, so missing data can never let a stock slip through by accident.

**Two sources.** Yahoo Finance covers every stock. Screener.in adds
shareholding, 10-year history and cash-flow quality, but only for a small
**personal shortlist** that only you can see (see
[§13](#13-screenerin-shortlist-personal)).

## Contents

[1. Quick start](#1-quick-start) ·
[2. Make commands](#2-make-commands) ·
[3. CLI reference](#3-cli-reference) ·
[4. How data flows](#4-how-data-flows) ·
[5. Metrics](#5-metrics) ·
[6. Banks, NBFCs and insurers](#6-banks-nbfcs-and-insurers) ·
[7. Screens and filters](#7-screens-and-filters) ·
[8. Presets](#8-presets) ·
[9. Web pages](#9-web-pages) ·
[10. HTTP API](#10-http-api) ·
[11. Database](#11-database) ·
[12. Configuration](#12-configuration) ·
[13. Screener.in shortlist (personal)](#13-screenerin-shortlist-personal) ·
[14. AI research](#14-ai-research) ·
[15. Nightly refresh](#15-nightly-refresh) ·
[16. Data quality and known issues](#16-data-quality-and-known-issues) ·
[17. Troubleshooting](#17-troubleshooting) ·
[18. Code map](#18-code-map) ·
[19. Roadmap](#19-roadmap)

---

## 1. Quick start

**One command, like `make ipo-run RESEARCH=1` for IPOs:**

```bash
make stocks-run RESEARCH=1     # refresh -> best picks -> AI research on the top 3 -> email to you
make stocks-run                # same without AI
make stocks-run DRY=1          # build everything but send nothing
make stocks-run NOREFRESH=1    # skip the data refresh (use what is stored)
```

Here is what it does:
1. Imports the NSE list if the database is empty.
2. Refreshes financial statements older than a week (`STOCKS_MAX_AGE_HOURS`,
   168), at most `STOCKS_DAILY_REFRESH` (400) per run at ~3 seconds each, so
   every stock is renewed about once a week. Then it updates **every** stock's
   price in bulk (about 3–4 minutes), so P/E, market cap and returns stay
   current. A daily run takes roughly 20–25 minutes plus any AI research.
3. Refreshes the Screener.in shortlist when `SCREENER_ENABLED` is on.
4. Ranks the `STOCKS_REPORT_PICKS` (10) stocks that pass the most presets.
5. With `RESEARCH=1`, runs AI research on the top `STOCKS_RESEARCH_TOP` (3).
   It reuses research less than `STOCKS_RESEARCH_MAX_AGE_DAYS` (7) old.
6. Emails the report: each pick, the screens it passes, its key ratios and
   the AI verdict with strengths and risks.

The email goes to **`EMAIL_TO` only**, never to subscribers. With a single
address it includes your Screener.in data and personal research. If
`EMAIL_TO` lists several addresses, that data is left out.

**Step by step:**

Run these from the repo root. They assume `make install` has already been run
once.

```bash
cd backend && uv pip install -r requirements.txt && cd ..   # adds yfinance (once)
make stocks-setup              # import the NSE list, then fetch the first 200 stocks
make stocks-screen PRESET=quality
make dev                       # open http://localhost:3000/stocks
```

`make stocks-setup` takes about 10–15 minutes. Stocks that have never been
fetched always go first. To fill the database there are two choices:
- let the daily `make stocks-run` do it, 400 stocks a day (about a week), or
- run `make stocks-refresh` once for the whole list (about 2–3 hours).

Either can be stopped with Ctrl+C: each stock is saved as soon as it is
fetched, and the next run carries on from there.

## 2. Make commands

Every target runs `cd backend && uv run python -m src.main stocks …`. They
work from PowerShell and cmd. `make help` lists them all.

| Target | What it does |
| --- | --- |
| `make stocks-run` | Daily job: refresh, picks, optional AI research, email to `EMAIL_TO`. `RESEARCH=1`, `DRY=1`, `NOREFRESH=1`. |
| `make stocks-setup` | First run: `stocks-universe`, then a refresh of `LIMIT` stocks (default 200). |
| `make stocks-universe` | Imports or updates the NSE equity list (EQ and BE series, about 2,600 symbols). |
| `make stocks-refresh` | Fetches Yahoo statements and quote for every stock older than `STOCKS_MAX_AGE_HOURS` (a week). No daily cap. |
| `make stocks-prices` | Bulk-updates every stored stock's price, P/E, market cap and returns (3–4 minutes). |
| `make stocks-screener` | Fetches Screener.in pages for the shortlist. Personal use only; needs `SCREENER_ENABLED=true` ([§13](#13-screenerin-shortlist-personal)). |
| `make stocks-research` | AI research. Starts from our numbers and searches the web only for the gaps ([§14](#14-ai-research)). Researches `SYMBOLS`, or else the top `LIMIT` (default 3) of the shortlist. `NOWEB=1` skips the web search. |
| `make stocks-recompute` | Re-derives all ratios from the stored raw data, with no network calls. |
| `make stocks-screen` | Prints the matching stocks as a table (30 rows by default). |
| `make stocks-presets` | Prints the top 10 for each preset. |

**Options.** Pass these as `NAME=value` after the target. All are optional.

| Option | Used by | Example | Meaning |
| --- | --- | --- | --- |
| `SYMBOLS` | refresh, screener | `SYMBOLS="TCS INFY"` | Only these NSE symbols. |
| `LIMIT` | refresh, setup, screener, screen | `LIMIT=500` | Refresh: at most N stocks. Screener: shortlist size. Screen: rows to print. |
| `MAX_AGE` | refresh, screener | `MAX_AGE=0` | Skip stocks fetched within N hours. `0` refetches everything. |
| `PRESET` | screen | `PRESET=value` | One of the [presets](#8-presets). |
| `WHERE` | screen | `WHERE="roce>=15 pe<=25"` | Extra conditions, separated by spaces. A single condition must not contain spaces. |
| `SORT` | screen | `SORT=roce` | Any [field](#5-metrics), or `symbol` / `name`. |
| `ORDER` | screen | `ORDER=asc` | `asc` or `desc`. |

Examples:

```bash
make stocks-refresh SYMBOLS="TCS INFY HDFCBANK" MAX_AGE=0   # refetch three stocks now
make stocks-refresh LIMIT=500                               # next 500 stalest
make stocks-screen PRESET=value LIMIT=50
make stocks-screen WHERE="roce>=20 debt_to_equity<=0.3 market_cap_cr>=1000" SORT=roce
make stocks-screen PRESET=growth WHERE="pe<=40"             # a preset plus your own conditions
```

## 3. CLI reference

These are the commands the make targets call. Run them from `backend/`.

```bash
uv run python -m src.main stocks universe
uv run python -m src.main stocks refresh  [--symbols TCS INFY] [--limit N] [--max-age HOURS] [--recompute]
uv run python -m src.main stocks screener [--symbols TCS INFY] [--limit N] [--max-age HOURS]
uv run python -m src.main stocks research [--symbols TCS] [--limit 3] [--no-web]
uv run python -m src.main stocks run [--research] [--email] [--dry-run] [--no-refresh]
uv run python -m src.main stocks screen  [--preset NAME] [--where "roce>=15"]... [--sort FIELD] [--order asc|desc] [--limit N]
```

Every command also accepts the global `--db-path` option. `refresh` prints a
progress line every 25 stocks and one for every failure. If nothing was stale,
it says so; pass `--max-age 0` to force a refetch. `screener` exits with code 2
when `SCREENER_ENABLED` is off. `screen` exits with code 2 when a filter,
field or preset name is wrong. The CLI runs on your machine, so `screen`
includes Screener.in fields for shortlisted stocks.

## 4. How data flows

```
NSE EQUITY_L.csv ──► stocks (universe)
                          │
Yahoo Finance (yfinance) ─┼─► stock_metrics.raw_json   (what Yahoo returned)
                          │         │ metrics.derive()
                          │         ▼
                          └─► stock_metrics.metrics_json (our ratios)
                                    │ screen.run_screen()
                                    ▼
                          CLI table · /api/stocks · /stocks pages
```

1. **Universe.** NSE's public `EQUITY_L.csv`, keeping the EQ (normal) and BE
   (trade-for-trade) series. A symbol that drops off the list is marked
   `active = 0` and its data is kept. A symbol that returns is reactivated.
2. **Fetch.** For each stock, `yahoo.fetch("TCS")` asks Yahoo for `TCS.NS`
   and collects:
   - the quote and profile (price, market cap, P/E, P/B, sector, industry,
     dividend, 52-week range, insider holding);
   - the annual income statement and balance sheet (up to 4 years);
   - quarterly revenue, operating income and net income;
   - two years of weekly closing prices.

   That is about 5 requests per stock, with `STOCKS_REQUEST_DELAY_SECONDS`
   between stocks.
3. **Store.** The raw payload is saved as JSON. This lets us change a formula
   and run `make stocks-recompute` without refetching anything.
4. **Derive.** `metrics.derive(raw)` turns the raw payload into the ratios
   described below.
5. **Failures.** If a fetch fails, the stock keeps its previous data and the
   error message is saved next to it. The stock page shows that message.
   Stocks that have never been fetched are refreshed first, then the stalest.

## 5. Metrics

Percentages are stored as percents (`15.2` means 15.2%). Amounts are in ₹
crore (1 crore = 10⁷). "Latest year" means the most recent annual statement.

| Key | Label | Formula | Better |
| --- | --- | --- | --- |
| `price` | Price | Current price (falls back to the regular market price) | — |
| `market_cap_cr` | Market cap | Market cap ÷ 10⁷ | — |
| `pe` | P/E | Yahoo's trailing P/E, else price ÷ trailing EPS. Blank for loss-makers | low |
| `pe_vs_sector` | P/E vs sector | P/E ÷ median P/E of the industry (see [§7](#7-screens-and-filters)) | low |
| `pb` | P/B | Price ÷ book value per share | low |
| `roe` | ROE | Net profit ÷ average of this year's and last year's equity | high |
| `roce` | ROCE | EBIT ÷ (total assets − current liabilities) | high |
| `debt_to_equity` | Debt / equity | Total debt ÷ shareholders' equity | low |
| `interest_cover` | Interest cover | EBIT ÷ interest expense. Blank when there is no interest | high |
| `revenue_cagr_3y` | Sales CAGR 3y | (latest ÷ 3 years ago)^(1/3) − 1 | high |
| `profit_cagr_3y` | Profit CAGR 3y | Same formula on net profit. Blank if either end is a loss | high |
| `peg` | PEG | P/E ÷ profit CAGR. Blank unless growth is positive | low |
| `operating_margin` | Operating margin | Operating income ÷ revenue | high |
| `net_margin` | Net margin | Net profit ÷ revenue | high |
| `dividend_yield` | Dividend yield | Annual dividend ÷ price | high |
| `promoter_holding` | Promoter holding | Screener.in's promoter stake for shortlisted stocks (personal view). Otherwise Yahoo's insider holding, which is roughly the promoter stake | high |
| `from_52w_high` | From 52w high | price ÷ 52-week high − 1. `0` means at the high, `-20` means 20% below it | high |
| `return_1y` | 1y return | Price change over 52 weeks | high |

**Screener.in fields.** These are filled only for the shortlist, and only in
your personal view ([§13](#13-screenerin-shortlist-personal)). Everywhere
else they are blank, so a condition on one of them matches only shortlisted
stocks.

| Key | Label | Formula | Better |
| --- | --- | --- | --- |
| `promoter_change_1y` | Promoter Δ 1y | Promoter stake now − 4 quarters ago, in percentage points. A company with no promoter group (HDFC Bank, ITC) shows 0 | high |
| `fii_holding` / `dii_holding` | FII / DII holding | Latest quarter's foreign / domestic institutional stake | — |
| `fii_change_1y` | FII Δ 1y | FII stake now − 4 quarters ago, in points | high |
| `sales_cagr_5y` / `_10y` | Sales CAGR 5y / 10y | Screener's compounded sales growth | high |
| `profit_cagr_5y` / `_10y` | Profit CAGR 5y / 10y | Screener's compounded profit growth | high |
| `roe_5y` | ROE 5y avg | Screener's 5-year average ROE | high |
| `cfo_to_profit_5y` | Cash / profit 5y | Operating cash flow ÷ net profit, each summed over the last 5 fiscal years (TTM excluded). Below about 0.8, profits are not turning into cash. Blank for financials | high |

How the inputs are chosen:

- **EBIT** uses Yahoo's EBIT. If that is missing, it uses operating income,
  and if that is missing too, pre-tax income plus interest. Yahoo's "Total
  Unusual Items" (asset sales, write-offs) are then subtracted, so a one-off
  gain cannot inflate ROCE. Vodafone Idea is the example that prompted this:
  a single exceptional gain made its ROCE look like 37%.
- **Net profit** uses "Net Income Common Stockholders", falling back to "Net
  Income". The same row is used at both ends of the CAGR, so growth is never
  measured between two different lines.
- **Zero or negative denominators** (negative equity, zero revenue) give a
  blank, never a large or negative ratio.
- The **"Better"** column sets the first sort direction when you click a
  column header, and the order used by the presets.

## 6. Banks, NBFCs and insurers

Lending is these companies' business, so their debt is raw material, not
leverage. ROCE, debt/equity, interest cover and operating margin say nothing
useful about them. A stock is treated as financial when Yahoo puts it in one
of these industries:

> Banks – Regional, Banks – Diversified, Credit Services, Mortgage Finance,
> Financial Conglomerates, Insurance – Life / Diversified / Property &
> Casualty / Specialty / Reinsurance, Insurance Brokers

For these stocks:

- The four ratios above are blank.
- Screen conditions on those four ratios are **skipped**, not failed. The
  exception is the **debt-free** preset, which excludes financials, because a
  lender is never "debt-free". The
  quality preset can therefore still return a bank, judged on its ROE,
  growth and size.
- The table and stock page show a **Financial** badge. Read ROE (and later
  GNPA/NIM, which are not available yet) instead.

## 7. Screens and filters

A condition is a string: `field op number`, where `op` is one of `>=`, `<=`,
`>` or `<`. Examples: `roce>=15`, `debt_to_equity<=0.5`, `from_52w_high>=-10`.
The same strings work in the CLI (`--where`), in make (`WHERE=`), in the API
(`f=`) and in preset definitions.

Rules:

- **All conditions must pass** (AND). The preset's conditions come first,
  followed by your own.
- **A missing value fails**, apart from the financial-stock exception in §6.
- **Search** (`q`) matches the symbol or the company name, ignoring case.
  **Sector** must match exactly.
- **Sorting.** The default is the preset's sort, otherwise market cap,
  largest first. Missing values always sort last, whichever the direction.
- **P/E vs sector.** A stock's P/E is divided by the median P/E of the other
  stocks in its *industry* that have a P/E. If fewer than 5 industry peers
  have a P/E, the *sector* median is used instead. `0.8` means 20% cheaper
  than its peers. The stock page shows the peer median next to the ratio.

## 8. Presets

Most presets require `market_cap_cr>=500`, which drops illiquid micro-caps
where the data is often unreliable.

| Key | Name | Conditions | Sorted by |
| --- | --- | --- | --- |
| `quality` | Quality compounders | ROCE ≥ 15, ROE ≥ 15, D/E ≤ 0.5, profit CAGR ≥ 10, mcap ≥ 500 | ROCE ↓ |
| `value` | Value | P/E vs sector ≤ 0.8, P/B ≤ 3, ROE ≥ 12, D/E ≤ 1, mcap ≥ 500 | P/E vs sector ↑ |
| `growth` | Growth | Sales CAGR ≥ 15, profit CAGR ≥ 20, ROE ≥ 15, mcap ≥ 500 | profit CAGR ↓ |
| `garp` | Growth at a reasonable price | PEG ≤ 1.5, ROCE ≥ 15, profit CAGR ≥ 15, mcap ≥ 500 | PEG ↑ |
| `dividend` | Dividend | Yield ≥ 2, ROE ≥ 10, D/E ≤ 1, mcap ≥ 500 | yield ↓ |
| `debt_free` | Debt-free | D/E ≤ 0.1, ROE ≥ 12, mcap ≥ 500. Excludes banks, NBFCs and insurers | ROE ↓ |
| `momentum` | Near 52-week high | Within 10% of the 52w high, 1y return ≥ 25, mcap ≥ 500 | 1y return ↓ |
| `cash_quality` | Cash-backed quality *(personal)* | ROCE ≥ 15, 5y ROE ≥ 15, cash/profit ≥ 0.8, promoter Δ ≥ −2, D/E ≤ 0.5 | 5y ROE ↓ |

`cash_quality` uses Screener.in fields, so it only appears in your personal
view and only finds shortlisted stocks. It is also left out when the shortlist
is built.

Presets are defined in `PRESETS` in `backend/src/stocks/screen.py`. To add
one, append a `Preset(...)` there. The API, the frontend buttons and the CLI
pick it up automatically.

## 9. Web pages

**`/stocks` (the screener)**

- **Top picks:** the 10 stocks passing the most presets (`GET
  /api/stocks/picks`, no AI needed), with each one's AI verdict when it has
  been researched. "Research top 5" queues AI research only for the top 5
  without research from the last week; runs go one at a time.
- The header cards show how many stocks are listed, how many have data and
  how many failed, plus when data was last fetched.
- **Preset screens:** cards; one click applies the conditions, which are
  shown underneath. **Customize this preset** turns them into ordinary
  conditions you can remove or add to.
- **My screens:** save the current preset, conditions, sector and sort under
  a name. Saved in this browser's localStorage, so they do not follow you
  to another device.
- **Search** (with a short delay while you type), a **sector** list with
  counts, and an **Add condition** builder (field, ≥ or ≤, value). Each
  condition appears as a chip; click it to remove it. **Clear all** resets
  everything.
- A sortable **table** with 50 rows per page. Sorting on a field outside the
  default columns adds that column to the table.
- All state is in the URL, so a bookmark or shared link reopens the same
  screen. An invalid condition shows a message instead of an error page.

**`/stocks/[symbol]` (the company page)**

- Price, 1-year change, sector and industry, and the Financial badge when it
  applies.
- **Key ratios:** the 18 Yahoo-based metrics. Hover one to see its formula.
- **Personal view, shortlisted stocks only:**
  - **Long-term quality:** the Screener.in fields plus Screener's 10/5/3-year
    growth, stock-price CAGR and ROE ranges.
  - **Shareholding pattern:** the last 8 quarters. A move of half a point or
    more is coloured.
  - **Pros and cons:** Screener's machine-generated checklist.
- **Price:** weekly closes for the last two years. The chart is green when the
  price went up over the period and red when it went down.
- **Quarterly results** and **profit & loss** by fiscal year (FY26 means the
  year ending March 2026): revenue, operating profit, OPM % and net profit,
  in ₹ crore. In your personal view a shortlisted stock shows Screener's 12
  years and 13 quarters instead of Yahoo's 4 years; the card subtitle names
  the source. For banks, "operating profit" is Screener's financing profit.
- **Peers:** the six largest companies in the same industry.
- **Cross-check links** to Screener.in, TradingView and NSE, plus the fetch
  time, listing date and ISIN.

## 10. HTTP API

All routes are read-only and need no token. Interactive docs are at
`http://127.0.0.1:8000/docs`.

**Personal requests.** A request is personal only when all of these hold:
- `SCREENER_ENABLED` is on;
- it carries `X-Personal-Data: 1`;
- it carries the right `X-API-Token`. If no `API_TOKEN` is configured, the
  request must instead come from this machine.

Only personal requests get Screener.in data. Everyone else gets the same
routes with Yahoo data only, and without the Screener fields and presets.

| Method | Path | Parameters / returns |
| --- | --- | --- |
| GET | `/api/stocks` | `preset`, `f` (repeatable), `q`, `sector`, `sort`, `order`, `limit` (1–200, default 50), `offset`. Returns `{items, total, limit, offset, filters, sort, order}`. A bad filter, sort or preset returns `400`. |
| GET | `/api/stocks/picks?limit=10` | The shortlist (stocks passing the most presets, max 50) as `[{rank, stock, screens, research_status, researched_at, verdict, confidence, conclusion, strengths, risks}]`. AI fields are null until the stock is researched. |
| GET | `/api/stocks/meta` | `{fields, presets, personal, sectors: [{name, count}], coverage: {listed, with_data, failed, last_fetched_at, screener}, source}`. Each field has a `group`: `core` or `screener`. |
| GET | `/api/stocks/{symbol}` | One row plus `isin`, `listing_date`, `fiscal_year_end`, `annual`, `quarterly` (oldest first, ₹ crore), `statements_source` (`yahoo` or `screener`), `screener` (personal only: `{url, consolidated, fetched_at, ratios, growth, shareholding: {periods, rows}, pros, cons}`), `prices` (`[{date, close}]`) and `peers`. An unknown symbol returns `404`. |

Each row has the shape `{symbol, name, series, sector, industry, is_financial,
sector_pe, fetched_at, error, metrics: {<field>: number | null}}`.

```bash
curl "http://127.0.0.1:8000/api/stocks?preset=quality&limit=5"
curl "http://127.0.0.1:8000/api/stocks?f=roce%3E%3D20&f=pe%3C%3D30&sort=roce"   # roce>=20, pe<=30
curl "http://127.0.0.1:8000/api/stocks/TCS"
curl -H "X-API-Token: $API_TOKEN" -H "X-Personal-Data: 1" "http://127.0.0.1:8000/api/stocks/TCS"   # personal
```

## 11. Database

Migration 9 (`src/database/migrations.py`) adds two tables to the same SQLite
file the IPO tracker uses (`IPO_DB_PATH`).

**`stocks`**: one row per NSE symbol.

| Column | Notes |
| --- | --- |
| `symbol` | Primary key, e.g. `TCS` |
| `name`, `series` | Company name; `EQ` or `BE` |
| `isin`, `listing_date`, `face_value` | From NSE; the date is stored in ISO format |
| `active` | `0` once the symbol leaves NSE's list |
| `updated_at` | Last universe import that touched the row |

**`stock_metrics`**: one row per stock and data source: `yahoo` for every
stock, `screener` for the shortlist. The foreign key cascades on delete.

| Column | Notes |
| --- | --- |
| `raw_json` | The source payload. Yahoo: `info`, `income`, `balance`, `quarterly`, `prices`, …. Screener: `ratios`, `tables` (quarters, profit-loss, balance-sheet, cash-flow, ratios, shareholding as `{periods, rows}`), `growth`, `pros`, `cons`, `url`, `consolidated` |
| `metrics_json` | The output of that source's `derive()` |
| `error` | The last fetch error. Old data is kept when a fetch fails |
| `fetched_at` | UTC ISO time of the last fetch attempt |

## 12. Configuration

These go in `backend/.env.local` (see `backend/.env.example`).

| Key | Default | Meaning |
| --- | --- | --- |
| `NSE_EQUITY_LIST_URL` | NSE archives `EQUITY_L.csv` | Source of the stock list |
| `STOCKS_REQUEST_DELAY_SECONDS` | `1.0` | Pause between stocks during a refresh. Raise it if Yahoo starts returning 429 errors |
| `STOCKS_MAX_AGE_HOURS` | `168` | A statement refresh skips stocks fetched within this many hours (prices update daily in bulk) |
| `STOCKS_DAILY_REFRESH` | `400` | Most statements `stocks run` refreshes per day; `0` means no cap |
| `SCREENER_ENABLED` | `false` | Turns on the personal Screener.in fetcher and personal API access |
| `SCREENER_MAX_STOCKS` | `50` | Shortlist size |
| `SCREENER_DELAY_SECONDS` | `4` | Pause between Screener.in pages |
| `SCREENER_MAX_AGE_HOURS` | `168` | Refetch a shortlisted stock at most weekly |
| `STOCKS_REPORT_PICKS` | `10` | Picks in the `stocks run` report |
| `STOCKS_RESEARCH_TOP` | `3` | How many of them get AI research with `RESEARCH=1` |
| `STOCKS_RESEARCH_MAX_AGE_DAYS` | `7` | Research newer than this is reused, not redone |

In `frontend/.env.local`, `OWNER_EMAIL` is your Google address. Only that
signed-in account gets the personal view, and it also needs `API_TOKEN` to
match the backend.

## 13. Screener.in shortlist (personal)

Screener.in adds what Yahoo lacks:
- the quarterly shareholding pattern;
- 10–12 years of P&L, balance sheet and cash flow;
- 5- and 10-year growth;
- its pros and cons.

**Terms of use.** Screener's terms allow "personal, non-commercial transitory
viewing only" and forbid copying, mirroring or public display. This fetcher is
built to stay inside personal use:

| Guard | How |
| --- | --- |
| Off by default | It does nothing until `SCREENER_ENABLED=true` is set in `backend/.env.local`. |
| Small | Only the shortlist: stocks passing our own Yahoo-based presets, ranked by how many presets they pass, then market cap, capped at `SCREENER_MAX_STOCKS` (50). |
| Slow | One page every `SCREENER_DELAY_SECONDS` (4 s), and each stock at most weekly (`SCREENER_MAX_AGE_HOURS`). That is 1–2 pages per stock, so about 3–7 minutes for 50 stocks. |
| Public pages only | It reads only company pages that load without login. No login and no `/user/` or export URLs (robots.txt disallows those). |
| Owner only | The API merges the data only for personal requests (§10). The frontend sends those only when you are signed in as `OWNER_EMAIL`. Other users, and any copy of the app deployed without that setup, see Yahoo data only. |
| Never shared | It never goes into emails, reports or AI prompts. Don't commit the database or share screenshots of the data. |

**Setup:**

1. In `backend/.env.local`, set `SCREENER_ENABLED=true` and a non-default
   `API_TOKEN`.
2. In `frontend/.env.local`, set the same `API_TOKEN` and
   `OWNER_EMAIL=<your Google address>`.
3. Run `make stocks-refresh` first, because the shortlist is built from Yahoo
   data.
4. Run `make stocks-screener`. Use `SYMBOLS="TCS INFY"` for specific stocks or
   `LIMIT=20` for a smaller shortlist.
5. Sign in on the site. Shortlisted stock pages now show the extra sections,
   and the condition builder lists the Screener fields under their own heading.

**Parsing.** `screener.py` reads `#top-ratios`, the `data-table` in each of
`#quarters`, `#profit-loss`, `#balance-sheet`, `#cash-flow`, `#ratios` and
`#shareholding` (the first, quarterly one), the `ranges-table`s under P&L, and
the `#analysis` pros and cons. It tries the consolidated page first and falls
back to standalone when the consolidated page has no P&L. If Screener changes
its HTML, fields go blank rather than wrong. Fix the selectors and run
`make stocks-recompute`, or refetch with `MAX_AGE=0`.

To fetch the shortlist on a schedule, add a second action to the nightly task
(§15) with the argument `run python -m src.main stocks screener`. It only
fetches stocks that are more than a week old.

## 14. AI research

The rule: **our numbers first; the web only for what they can't answer.**

1. **Our facts (`D1…`).** Built from data already in the database, with no
   AI and no web:
   - every Yahoo ratio and the P/E against the industry median;
   - revenue, operating profit and net profit by year, plus the last 5
     quarters;
   - the 5 largest industry peers with their multiples;
   - which presets the stock passes.

   For your Screener.in shortlist (personal runs only), the facts also
   include:
   - 10–12 years of results;
   - the quarterly shareholding of promoters, FIIs, DIIs and the public;
   - 3/5/10-year growth ranges;
   - operating and free cash flow, borrowings, debtor days and ROCE by year;
   - the cash/profit ratio.
2. **Web search for gaps (`W1…`).** The researcher gets the full list of our
   facts, marked "do NOT search for these again", and a short list of what to
   find:
   - the business and its segments;
   - management commentary and guidance from the latest results or earnings
     call;
   - material news from the last 12 months;
   - governance: promoter pledge, auditor issues, SEBI actions, related-party
     transactions, credit rating.

   It also searches for anything we are missing:
   - shareholding, when the stock isn't on the Screener shortlist;
   - bank metrics (GNPA/NNPA, NIM, CASA, capital adequacy) for financial
     stocks;
   - any core ratio that is blank.

   If web search is off (`NOWEB=1`) or fails, the run continues on our
   numbers alone and says so in its notes.
3. **Analysis.** Same pipeline as IPO research (`src/research/orchestrator.py`,
   `analyse()`):
   - four isolated perspectives: business quality, financial quality,
     valuation, and risks & governance;
   - a citation gate that drops points citing unknown facts;
   - an independent verifier, with the optional challenger;
   - a verdict: **Strong**, **Watch** or **Avoid**, with three strengths,
     three risks and what would change the view.

   The prompts tell every model that when a web figure conflicts with one of
   our database figures, ours wins.

**Where to run it:**
- **Stock page:** the **Run AI research** button at the bottom (signed-in
  users). Once a result exists, the button reappears only after a week, as
  **Refresh research**, so the quota isn't spent by accident. You can leave
  the page while it runs.
- **CLI:**
  ```bash
  make stocks-research SYMBOLS="TCS KPITTECH"   # specific stocks
  make stocks-research LIMIT=5                  # top 5 of the shortlist
  make stocks-research SYMBOLS=TCS NOWEB=1      # our numbers only, no web
  ```

**Cost and speed.** About 7 model calls and 2–5 minutes per stock with the
`claude-code` provider. Runs go one at a time, and calls within a run are
capped by `LLM_MAX_CONCURRENCY`.

**Privacy.** A run that used Screener.in data is stored as `personal` and is
shown only to personal requests (you as `OWNER_EMAIL`, or the CLI). Other
users see only runs built from Yahoo data and the web. Research is never put
in emails or reports.

**Storage.** Migration 10 adds `stock_research_runs` (with `personal`) and
`stock_ai_outputs`, which mirror the IPO tables. Each output records the
provider, model, prompt version (`stock-research-v1`), input hash and tokens.
Runs left unfinished by a restart are marked failed when the API starts.

**API:**

| Method | Path | Notes |
| --- | --- | --- |
| POST* | `/api/stocks/{symbol}/research` | Queues a run and returns `202` with `{id, status, …}`. `409` if AI is off, `404` for an unknown symbol |
| GET | `/api/stocks/{symbol}/research` | Newest run visible to the caller, with `outputs` and `latest_completed`, or `null` |

\* needs `X-API-Token`. Add `X-Personal-Data: 1` to include Screener data.

## 15. Nightly refresh

The simplest schedule is one daily task that runs `make stocks-run RESEARCH=1`,
or `uv run python -m src.main stocks run --email --research` from
`backend/`. It refreshes, researches and emails in one go. The details below
cover a refresh-only task.

Yahoo's fundamentals change at most once a quarter and prices change daily.
`stocks run` already handles both: statements weekly in batches of 400,
prices daily in bulk. A refresh-only task (no report) would run
`stocks refresh` for the statements and `stocks prices` for prices. Register
it separately from the IPO job. Run this in PowerShell from `backend/`:

```powershell
$uv = (Get-Command uv).Source
$backend = (Get-Location).Path
$action = New-ScheduledTaskAction -Execute $uv -Argument 'run python -m src.main stocks refresh' -WorkingDirectory $backend
$trigger = New-ScheduledTaskTrigger -Daily -At 01:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 4)
Register-ScheduledTask -TaskName 'Market Lens stocks refresh' -Action $action -Trigger $trigger -Settings $settings
```

Run `make stocks-universe` about once a week to pick up new listings. It is
quick, so you can also add it as a second action on the same task.

## 16. Data quality and known issues

- **Yahoo's Indian fundamentals have gaps and errors.** HDFC Bank's equity on
  Yahoo looks too high, which makes its ROE about 9% when the real figure is
  roughly 14–17%. Use the cross-check links before acting on any number that
  looks surprising.
- **Consolidated or standalone** follows whatever Yahoo has; it is usually
  consolidated.
- **Shareholding only for the shortlist** (Screener.in, personal view).
  Elsewhere, promoter holding is Yahoo's insider figure, an approximation.
  Promoter **pledge** is not on Screener's free page and is still missing.
- **No bank-specific ratios** (GNPA, NIM, CASA) yet.
- **3-year CAGR needs 4 annual statements.** Recently listed companies show a
  blank.
- **Speed.** A full statement refresh of about 2,600 stocks takes 2–3 hours
  at the default delay (about 6 Yahoo requests per stock), which is why the
  daily run spreads it over a week and updates prices in bulk instead.
- **52-week high between full fetches** comes from weekly closes, so it can
  sit slightly below Yahoo's intraday high until the stock's weekly refresh.
- **Charts** use weekly closes, so the price on the chart can lag the quote by
  a few days.

## 17. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `/stocks` says no data / `0 match` | Run `make stocks-setup`, or check that `make stocks-refresh` has finished. |
| `Nothing stale` | Everything was fetched within `STOCKS_MAX_AGE_HOURS`. Use `MAX_AGE=0` to force a refetch. |
| `ModuleNotFoundError: yfinance` | `cd backend && uv pip install -r requirements.txt` |
| Many `failed: … 429` / rate-limit errors | Raise `STOCKS_REQUEST_DELAY_SECONDS` to 2–3 and run the refresh again. Failed stocks are retried. |
| One stock is always blank | Yahoo has no `.NS` data for it (common for very small or BE-series stocks). The page shows the error. |
| `Unknown field` / exit code 2 | Check the spelling against the [field keys](#5-metrics). Conditions use `>=`, `<=`, `>` or `<`. |
| Ratios look wrong after a code change | `make stocks-recompute` (re-derives both Yahoo and Screener data) |
| `Screener.in fetching is off` | Set `SCREENER_ENABLED=true` in `backend/.env.local`. |
| `Nothing to fetch` from `stocks-screener` | The shortlist is empty (run `make stocks-refresh` first), or it was fetched within a week (`MAX_AGE=0`). |
| No Screener sections on the stock page | Check that you are signed in as `OWNER_EMAIL`, that `API_TOKEN` matches in both `.env.local` files, that `SCREENER_ENABLED=true`, and that the stock is on the shortlist. |
| Screener fields all blank after a fetch | Screener changed its HTML. See "Parsing" in §13. |
| Research button greyed out | AI is off (`LLM_ENABLED`), or you are not signed in. After a completed run it comes back after 7 days. |
| Research note "web research unavailable" | The researcher role needs the `claude-code` provider with web tools. The run used our numbers only. |
| `make help` shows a syntax error in Git Bash | Run make from PowerShell or cmd. The stock targets themselves work in every shell. |

## 18. Code map

| Path | Role |
| --- | --- |
| `backend/src/stocks/universe.py` | Downloads and parses NSE's `EQUITY_L.csv` |
| `backend/src/stocks/yahoo.py` | yfinance fetch: quote, statements, quarterly results, weekly prices |
| `backend/src/stocks/metrics.py` | `derive()`, `cagr()`, the list of financial industries |
| `backend/src/stocks/screen.py` | `FIELDS`, `PRESETS`, filter parsing, sector P/E, `run_screen()` |
| `backend/src/stocks/store.py` | SQLite reads and writes for `stocks` and `stock_metrics` |
| `backend/src/stocks/screener.py` | Screener.in fetch, HTML `parse()`, Screener `derive()` |
| `backend/src/stocks/__init__.py` | `refresh()`, `refresh_screener()`, `shortlist()`, `load(personal=…)`, `recompute()` |
| `backend/src/stocks/research.py` | AI research: our facts, gap list, web gather, `StockResearchJobs` |
| `backend/src/stocks/statements.py` | Annual and quarterly results from Yahoo or Screener |
| `backend/src/api/stocks.py` | `/api/stocks` routes, including research |
| `backend/tests/test_stocks.py` | Offline tests (Yahoo is faked) |
| `backend/tests/test_stocks_screener.py` | Parser on synthetic HTML, opt-in, shortlist, owner-only API |
| `backend/tests/test_stocks_research.py` | Research with a scripted fake `claude` CLI: facts, gaps, no-web, failures, privacy, API |
| `frontend/lib/stocks.ts` | Types, URL state, API client, formatting |
| `frontend/lib/stocks-server.ts` | `personalHeaders()`: owner check for Screener data |
| `frontend/app/stocks/` | Route pages |
| `frontend/components/stocks/` | Filters, table, detail page, price chart, Screener panel, AI research panel |
| `frontend/app/api/stocks/[symbol]/research/route.ts` | Proxy that adds the token (and personal headers for the owner) |

To **add a metric**:

1. Compute it in `derive()` (return `None` when it cannot be computed).
2. Add a `Field` to `FIELDS`.
3. Run `make stocks-recompute`.

The frontend reads the field list from `/api/stocks/meta`, so the new metric
appears in the condition builder and the key-ratio grid without any frontend
changes.

## 19. Roadmap

The checklist is in `docs/tasks.md`.

- **Phase 1b:** done. The personal Screener.in shortlist covers shareholding,
  long history and cash quality. Promoter pledge still needs a source.
- **Phase 2:** value, quality, growth, momentum and risk scores, each with an
  explanation and a confidence level.
- **Phase 3:** broker CSV import (Zerodha, Groww, Upstox), with a suggestion
  to add, hold, trim or exit each holding, plus concentration checks.
- **Phase 4:** done. AI research (§14), the Top picks section on `/stocks`,
  and the stock picks email (`make stocks-run`, sent to `EMAIL_TO` only).
