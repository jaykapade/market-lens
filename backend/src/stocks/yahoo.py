"""Yahoo Finance fetcher (via ``yfinance``) for NSE stocks.

Returns a small JSON-safe ``raw`` dict: the quote fields we use plus the
annual statement rows our own ratios need. Yahoo's ready-made ratios are
inconsistent in units (``debtToEquity`` is a percent, ``dividendYield``
changed scale between versions), so :mod:`src.stocks.metrics` derives its
numbers from the statements instead.
"""

from __future__ import annotations

import logging
import math
from typing import Any

logger = logging.getLogger(__name__)

SOURCE = "yahoo"

INFO_FIELDS = (
    "longName",
    "sector",
    "industry",
    "currency",
    "currentPrice",
    "regularMarketPrice",
    "marketCap",
    "sharesOutstanding",
    "trailingPE",
    "trailingEps",
    "priceToBook",
    "bookValue",
    "dividendRate",
    "fiftyTwoWeekHigh",
    "fiftyTwoWeekLow",
    "52WeekChange",
    "fiftyDayAverage",
    "twoHundredDayAverage",
    "heldPercentInsiders",
    "beta",
)

INCOME_ROWS = (
    "Total Revenue",
    "Operating Income",
    "EBIT",
    "Total Unusual Items",
    "Interest Expense",
    "Pretax Income",
    "Net Income",
    "Net Income Common Stockholders",
)

BALANCE_ROWS = (
    "Total Assets",
    "Current Liabilities",
    "Total Debt",
    "Stockholders Equity",
    "Cash And Cash Equivalents",
)


class YahooError(Exception):
    """No usable data for a symbol (delisted, unknown or blocked)."""


def yahoo_symbol(nse_symbol: str) -> str:
    return f"{nse_symbol}.NS"


def _clean(value: Any) -> Any:
    """JSON-safe scalar: NaN/inf become ``None``, numpy types become Python."""

    if value is None or isinstance(value, str | bool):
        return value
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) or math.isinf(number) else number


def _statement(frame: Any, rows: tuple[str, ...]) -> tuple[list[str], dict[str, list]]:
    """Newest-first fiscal year ends and the requested rows from a DataFrame."""

    if frame is None or getattr(frame, "empty", True):
        return [], {}
    years = [str(column)[:10] for column in frame.columns]
    values = {
        row: [_clean(v) for v in frame.loc[row].tolist()]
        for row in rows
        if row in frame.index
    }
    return years, values


def fetch(nse_symbol: str) -> dict[str, Any]:
    """Fetch one stock. Raises :class:`YahooError` when Yahoo has nothing."""

    import yfinance as yf  # heavy import (pandas); only the CLI needs it

    ticker = yf.Ticker(yahoo_symbol(nse_symbol))
    try:
        info = ticker.info or {}
    except Exception as exc:  # yfinance raises many types on 404/blocks
        raise YahooError(f"{type(exc).__name__}: {exc}") from exc

    if _clean(info.get("currentPrice") or info.get("regularMarketPrice")) is None:
        raise YahooError("no price (unknown or delisted symbol)")

    raw: dict[str, Any] = {"info": {key: _clean(info.get(key)) for key in INFO_FIELDS}}
    try:
        raw["income_years"], raw["income"] = _statement(ticker.income_stmt, INCOME_ROWS)
        raw["balance_years"], raw["balance"] = _statement(ticker.balance_sheet, BALANCE_ROWS)
    except Exception as exc:  # statements are optional; keep the quote
        logger.warning("%s: statements unavailable (%s)", nse_symbol, exc)
        raw.setdefault("income_years", [])
        raw.setdefault("income", {})
        raw["balance_years"], raw["balance"] = [], {}
    try:
        raw["quarter_years"], raw["quarterly"] = _statement(
            ticker.quarterly_income_stmt, ("Total Revenue", "Operating Income", "Net Income")
        )
    except Exception as exc:
        logger.warning("%s: quarterly results unavailable (%s)", nse_symbol, exc)
        raw["quarter_years"], raw["quarterly"] = [], {}
    raw["prices"] = _weekly_closes(ticker)
    return raw


def fetch_prices(nse_symbols: list[str], *, chunk: int = 100) -> dict[str, list[list]]:
    """Two years of weekly closes for many stocks, ``chunk`` symbols per request.

    One bulk download per chunk instead of ~6 requests per stock, so every
    stock's price can be updated daily in minutes. Symbols Yahoo returns
    nothing for are left out.
    """

    import yfinance as yf

    # yfinance logs an ERROR per symbol without data (suspended, renamed);
    # those just keep their stored price, so keep the console quiet.
    yf_logger = logging.getLogger("yfinance")
    level = yf_logger.level
    yf_logger.setLevel(logging.CRITICAL)
    try:
        return _download_closes(yf, nse_symbols, chunk)
    finally:
        yf_logger.setLevel(level)


def _download_closes(yf: Any, nse_symbols: list[str], chunk: int) -> dict[str, list[list]]:
    closes: dict[str, list[list]] = {}
    for start in range(0, len(nse_symbols), chunk):
        batch = nse_symbols[start : start + chunk]
        try:
            frame = yf.download(
                [yahoo_symbol(s) for s in batch],
                period="2y",
                interval="1wk",
                auto_adjust=True,
                group_by="ticker",
                threads=True,
                progress=False,
            )
        except Exception as exc:  # one bad chunk never stops the update
            logger.warning("bulk prices failed for %s..%s (%s)", batch[0], batch[-1], exc)
            continue
        if frame is None or frame.empty:
            continue
        for symbol in batch:
            try:
                series = frame[yahoo_symbol(symbol)]["Close"]
            except KeyError:
                continue
            points = [
                [str(index)[:10], round(float(close), 2)]
                for index, close in series.items()
                if _clean(close) is not None
            ]
            if points:
                closes[symbol] = points
    return closes


def apply_prices(raw: dict[str, Any], closes: list[list], fetched_at: str) -> dict[str, Any]:
    """Move a stored payload to the latest close, keeping its statements.

    Market cap, P/E and P/B scale with the price; the 52-week high and 1-year
    change come from the weekly closes (close-based, so the high can sit a
    little below Yahoo's intraday figure until the next full fetch).
    """

    info = dict(raw.get("info") or {})
    price = closes[-1][1]
    old = info.get("currentPrice") or info.get("regularMarketPrice")
    if old and old > 0:
        scale = price / old
        for key in ("marketCap", "trailingPE", "priceToBook"):
            if info.get(key) is not None:
                info[key] = info[key] * scale
    info["currentPrice"] = info["regularMarketPrice"] = price
    year = closes[-53:]
    info["fiftyTwoWeekHigh"] = max(close for _, close in year)
    info["fiftyTwoWeekLow"] = min(close for _, close in year)
    if len(closes) >= 53 and closes[-53][1] > 0:
        info["52WeekChange"] = price / closes[-53][1] - 1
    return {**raw, "info": info, "prices": closes, "prices_at": fetched_at}


def _weekly_closes(ticker: Any) -> list[list]:
    """Two years of weekly closes as ``[[date, close], ...]`` oldest first."""

    try:
        history = ticker.history(period="2y", interval="1wk", auto_adjust=True)
    except Exception as exc:
        logger.warning("price history unavailable (%s)", exc)
        return []
    if history is None or history.empty:
        return []
    return [
        [str(index)[:10], round(close, 2)]
        for index, close in history["Close"].items()
        if _clean(close) is not None
    ]
