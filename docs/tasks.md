# Stock screener + portfolio — task list

Delete this file when every phase is done.

## Phase 1 — data + screener

- [x] Migration 9: `stocks` (NSE list) and `stock_metrics` (per source, JSON)
- [x] NSE universe import (`EQUITY_L.csv`, EQ + BE series)
- [x] Yahoo fetcher + own derived metrics (ROCE, D/E, interest cover, 3y CAGR, PEG)
- [x] Screen engine: fields, presets, sector-relative P/E, bank handling
- [x] CLI: `stocks universe | refresh | screen`
- [x] API: `/api/stocks`, `/api/stocks/meta`, `/api/stocks/{symbol}`
- [x] Frontend `/stocks` page: presets, filters, sortable table
- [x] Stock page `/stocks/[symbol]`: ratios, price chart, quarterly + annual results, peers
- [x] Tests + docs
- [ ] Run the full `stocks refresh` and add it to the nightly schedule
- [x] Shareholding pattern (Screener.in shortlist, Phase 1b)
- [ ] Promoter pledge (not on Screener's free page; needs another source)

## Phase 1b — personal Screener.in fetcher (opt-in, off by default)

- [x] Shortlist fetcher: stocks passing our presets (max 50), 4 s/page, weekly, owner-only in API/UI, never emailed
- [ ] Enable it locally (`SCREENER_ENABLED`, `OWNER_EMAIL`) and check the stock page signed in

## Phase 2 — score

- [ ] Value / quality / growth / momentum / risk score with explanations + confidence

## Phase 3 — portfolio

- [ ] Broker CSV upload (Zerodha / Groww / Upstox) per signed-in user
- [ ] Add / Hold / Trim / Exit per holding, concentration + sector checks, new ideas

## Phase 4 — AI + email

- [x] AI research per stock: our numbers (Yahoo + Screener) first, web only for gaps; page button + `make stocks-research`
- [x] Stock picks email: `make stocks-run RESEARCH=1` (to EMAIL_TO only, not subscribers)
