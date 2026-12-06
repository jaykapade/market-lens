"""Stock screener: NSE universe, Yahoo fundamentals, derived metrics, screens.

Yahoo data covers every stock. Screener.in data (``screener.py``) covers only
a personal shortlist and is merged in by :func:`load` when ``personal`` is set.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from src import config
from src.stocks import screener, store, yahoo
from src.stocks.metrics import derive
from src.stocks.screen import FIELDS, PRESETS, run_screen, uses_screener
from src.utils.http import RateLimiter

logger = logging.getLogger(__name__)


@dataclass
class RefreshResult:
    fetched: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)


def refresh(
    *,
    symbols: list[str] | None = None,
    limit: int | None = None,
    max_age_hours: float | None = None,
    delay_seconds: float | None = None,
    fetch: Callable[[str], dict] = yahoo.fetch,
    on_progress: Callable[[int, int, str, str | None], None] | None = None,
    db_path: store.DbPath = None,
) -> RefreshResult:
    """Fetch Yahoo data for stale symbols and store raw + derived metrics."""

    todo = store.symbols_to_refresh(
        yahoo.SOURCE,
        max_age_hours=config.STOCKS_MAX_AGE_HOURS if max_age_hours is None else max_age_hours,
        symbols=symbols,
        limit=limit,
        db_path=db_path,
    )
    limiter = RateLimiter(
        config.STOCKS_REQUEST_DELAY_SECONDS if delay_seconds is None else delay_seconds
    )
    result = RefreshResult()
    for index, symbol in enumerate(todo, start=1):
        limiter.wait()
        try:
            raw = fetch(symbol)
            metrics = derive(raw)
        except Exception as exc:  # one bad symbol (fetch or parse) never stops the run
            error = str(exc)[:300]
            store.save_metrics(symbol, yahoo.SOURCE, error=error, db_path=db_path)
            result.failed.append((symbol, error))
        else:
            store.save_metrics(symbol, yahoo.SOURCE, raw=raw, metrics=metrics, db_path=db_path)
            result.fetched += 1
            error = None
        if on_progress:
            on_progress(index, len(todo), symbol, error)
    return result


def update_prices(
    *,
    symbols: list[str] | None = None,
    fetch_prices: Callable[[list[str]], dict[str, list[list]]] = yahoo.fetch_prices,
    db_path: store.DbPath = None,
) -> int:
    """Bulk-update every stored stock to its latest price; returns how many moved.

    Stocks never fetched are skipped: they have no statements to price against.
    """

    from datetime import UTC, datetime

    rows = dict(store.stored_raw(yahoo.SOURCE, db_path=db_path))
    wanted = [s for s in (symbols or sorted(rows)) if s in rows]
    closes = fetch_prices(wanted)
    now = datetime.now(UTC).isoformat()
    for symbol, points in closes.items():
        if symbol in rows and points:
            raw = yahoo.apply_prices(rows[symbol], points, now)
            store.set_raw(symbol, yahoo.SOURCE, raw, derive(raw), db_path=db_path)
    return sum(1 for s in closes if s in rows)


def recompute(db_path: store.DbPath = None) -> int:
    """Re-derive metrics from stored raw data (after a formula change)."""

    count = 0
    for source, derive_fn in ((yahoo.SOURCE, derive), (screener.SOURCE, screener.derive)):
        rows = store.stored_raw(source, db_path=db_path)
        for symbol, raw in rows:
            store.set_metrics(symbol, source, derive_fn(raw), db_path=db_path)
        count += len(rows)
    return count


# --- Screener.in shortlist (personal use only) ---------------------------------

SCREENER_FIELDS = tuple(k for k, f in FIELDS.items() if f.group == "screener")


class ScreenerDisabled(RuntimeError):
    """``SCREENER_ENABLED`` is off."""


def load(*, personal: bool = False, db_path: store.DbPath = None) -> list[dict[str, Any]]:
    """Every active stock with Yahoo metrics; Screener.in data only if ``personal``.

    With ``personal`` (and ``SCREENER_ENABLED``) shortlisted stocks gain the
    Screener-only fields, and their promoter holding replaces Yahoo's insider
    figure. Everyone else sees Yahoo data only.
    """

    stocks = store.load_stocks(yahoo.SOURCE, db_path=db_path)
    if not (personal and config.SCREENER_ENABLED):
        return stocks
    extra = store.load_metrics(screener.SOURCE, db_path=db_path)
    for stock in stocks:
        data = extra.get(stock["symbol"])
        if not data:
            continue
        for key in SCREENER_FIELDS:
            stock[key] = data.get(key)
        if stock.get("is_financial"):
            # Deposits flow through operating cash: meaningless for lenders.
            stock["cfo_to_profit_5y"] = None
        if data.get("promoter_holding") is not None:
            stock["promoter_holding"] = data["promoter_holding"]
        stock["screener_fetched_at"] = data.get("fetched_at")
    return stocks


def shortlist(limit: int | None = None, db_path: store.DbPath = None) -> list[str]:
    """Stocks passing our Yahoo-based presets, most presets matched first.

    Ties go to the larger company. Presets that need Screener.in fields are
    left out, so the shortlist never depends on data it is meant to fetch.
    """

    stocks = store.load_stocks(yahoo.SOURCE, db_path=db_path)
    hits: dict[str, int] = {}
    caps: dict[str, float] = {}
    for preset in PRESETS.values():
        if uses_screener(preset):
            continue
        result = run_screen(stocks, preset=preset.key, limit=len(stocks) or 1)
        for stock in result.items:
            hits[stock["symbol"]] = hits.get(stock["symbol"], 0) + 1
            caps[stock["symbol"]] = stock.get("market_cap_cr") or 0
    ranked = sorted(hits, key=lambda s: (-hits[s], -caps[s]))
    cap = config.SCREENER_MAX_STOCKS if limit is None else limit
    return ranked[:cap]


def refresh_screener(
    *,
    symbols: list[str] | None = None,
    limit: int | None = None,
    max_age_hours: float | None = None,
    delay_seconds: float | None = None,
    fetch: Callable[[str], dict] = screener.fetch,
    on_progress: Callable[[int, int, str, str | None], None] | None = None,
    db_path: store.DbPath = None,
) -> RefreshResult:
    """Fetch Screener.in pages for the shortlist (or ``symbols``), slowly."""

    if not config.SCREENER_ENABLED:
        raise ScreenerDisabled(
            "Screener.in fetching is off. Set SCREENER_ENABLED=true in backend/.env.local "
            "(personal use only)."
        )
    wanted = [s.upper() for s in symbols] if symbols else shortlist(limit, db_path=db_path)
    if not wanted:
        return RefreshResult()
    todo = store.symbols_to_refresh(
        screener.SOURCE,
        max_age_hours=config.SCREENER_MAX_AGE_HOURS if max_age_hours is None else max_age_hours,
        symbols=wanted,
        db_path=db_path,
    )
    limiter = RateLimiter(
        config.SCREENER_DELAY_SECONDS if delay_seconds is None else delay_seconds
    )
    result = RefreshResult()
    for index, symbol in enumerate(todo, start=1):
        limiter.wait()
        try:
            raw = fetch(symbol)
            metrics = screener.derive(raw)
        except Exception as exc:  # one bad page (fetch or parse) never stops the run
            error = f"{type(exc).__name__}: {exc}"[:300]
            store.save_metrics(symbol, screener.SOURCE, error=error, db_path=db_path)
            result.failed.append((symbol, error))
        else:
            store.save_metrics(symbol, screener.SOURCE, raw=raw, metrics=metrics, db_path=db_path)
            result.fetched += 1
            error = None
        if on_progress:
            on_progress(index, len(todo), symbol, error)
    return result
