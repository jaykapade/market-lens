"""Personal Screener.in fetcher for a shortlist of stocks (opt-in, off by default).

Screener.in's terms allow "personal, non-commercial transitory viewing only",
so this is deliberately small: it only runs with ``SCREENER_ENABLED=true``,
only for stocks that already pass our own screens (capped by
``SCREENER_MAX_STOCKS``), one page every ``SCREENER_DELAY_SECONDS``, and the
data stays in the local database. Never send it in emails or show it to other
users.

What it adds over Yahoo: the shareholding pattern (promoters, FIIs, DIIs),
5/10-year growth, 5-year ROE, cash-flow quality and Screener's pros/cons.
"""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup, Tag

from src import config
from src.utils.http import create_session

SOURCE = "screener"
BASE_URL = "https://www.screener.in/company/{symbol}/{view}"
TABLES = ("quarters", "profit-loss", "balance-sheet", "cash-flow", "ratios", "shareholding")

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


class ScreenerError(RuntimeError):
    """A page that could not be fetched or holds no financial data."""


def _number(text: str) -> float | None:
    match = _NUMBER_RE.search(text.replace(",", ""))
    return float(match.group()) if match else None


def _label(cell: Tag) -> str:
    # First text only: drops the "+" expand marker and tooltip help text.
    return next(cell.stripped_strings, "")


def _table(table: Tag) -> dict[str, Any]:
    periods = [th.get_text(" ", strip=True) for th in table.find_all("th")][1:]
    rows: dict[str, list[float | None]] = {}
    for tr in table.find_all("tr"):
        cells = tr.find_all("td")
        if len(cells) < 2:
            continue
        label = _label(cells[0])
        if label and label not in rows and label != "Raw PDF":
            rows[label] = [_number(td.get_text(" ", strip=True)) for td in cells[1:]]
    return {"periods": periods, "rows": rows}


def parse(html: str) -> dict[str, Any]:
    """Pull the top ratios, statement tables, growth ranges and pros/cons."""

    soup = BeautifulSoup(html, "html.parser")

    ratios: dict[str, list[float]] = {}
    for item in soup.select("#top-ratios li"):
        name = item.select_one(".name")
        if name:
            values = [_number(n.get_text()) for n in item.select(".number")]
            ratios[name.get_text(" ", strip=True)] = [v for v in values if v is not None]

    tables: dict[str, Any] = {}
    for section_id in TABLES:
        section = soup.find("section", id=section_id)
        table = section.find("table", class_="data-table") if section else None
        if table:  # shareholding: the first table is quarterly, the second yearly
            tables[section_id] = _table(table)

    growth: dict[str, dict[str, float | None]] = {}
    for table in soup.select("#profit-loss table.ranges-table"):
        title = table.find("th")
        if not title:
            continue
        growth[title.get_text(" ", strip=True)] = {
            tr.find_all("td")[0].get_text(strip=True).rstrip(":"): _number(
                tr.find_all("td")[1].get_text()
            )
            for tr in table.find_all("tr")
            if len(tr.find_all("td")) == 2
        }

    def points(selector: str) -> list[str]:
        return [li.get_text(" ", strip=True) for li in soup.select(selector)]

    return {
        "ratios": ratios,
        "tables": tables,
        "growth": growth,
        "pros": points("#analysis .pros li"),
        "cons": points("#analysis .cons li"),
    }


def _has_data(parsed: dict[str, Any]) -> bool:
    rows = (parsed["tables"].get("profit-loss") or {}).get("rows") or {}
    return any(v is not None for values in rows.values() for v in values)


def fetch(symbol: str, *, session=None) -> dict[str, Any]:
    """Consolidated figures when Screener has them, else standalone."""

    session = session or create_session()
    session.headers["Accept"] = "text/html"
    for view in ("consolidated/", ""):
        url = BASE_URL.format(symbol=symbol, view=view)
        response = session.get(url, timeout=config.REQUEST_TIMEOUT)
        if response.status_code == 404:
            raise ScreenerError(f"{symbol} not found on Screener.in")
        response.raise_for_status()
        parsed = parse(response.text)
        if _has_data(parsed):
            return {**parsed, "consolidated": bool(view), "url": url}
    raise ScreenerError(f"No financial data on Screener.in for {symbol}")


# --- derived metrics ----------------------------------------------------------


def _latest(table: dict | None, row: str, back: int = 0) -> float | None:
    values = ((table or {}).get("rows") or {}).get(row) or []
    present = [v for v in values if v is not None]
    return present[-1 - back] if len(present) > back else None


def _range(growth: dict, title: str, period: str) -> float | None:
    return (growth.get(title) or {}).get(period)


def _sum_last(table: dict | None, row: str, count: int, skip_ttm: bool = False) -> float | None:
    if not table:
        return None
    values = (table.get("rows") or {}).get(row) or []
    if skip_ttm and table.get("periods") and table["periods"][-1] == "TTM":
        values = values[:-1]
    window = values[-count:]
    if len(window) < count or any(v is None for v in window):
        return None
    return sum(window)


def derive(raw: dict[str, Any]) -> dict[str, Any]:
    """Screener-only metrics. Percentages as percents; missing is ``None``."""

    tables = raw.get("tables") or {}
    holding = tables.get("shareholding")
    growth = raw.get("growth") or {}

    promoters = _latest(holding, "Promoters")
    promoters_year_ago = _latest(holding, "Promoters", 4)
    if holding and "Promoters" not in (holding.get("rows") or {}):
        # No promoter group at all (e.g. HDFC Bank, ITC): 0%, not unknown.
        promoters = 0.0
        promoters_year_ago = 0.0 if len(holding.get("periods") or []) > 4 else None
    fiis = _latest(holding, "FIIs")
    fiis_year_ago = _latest(holding, "FIIs", 4)

    cfo = _sum_last(tables.get("cash-flow"), "Cash from Operating Activity", 5)
    profit = _sum_last(tables.get("profit-loss"), "Net Profit", 5, skip_ttm=True)

    def change(now: float | None, before: float | None) -> float | None:
        return None if now is None or before is None else round(now - before, 2)

    return {
        "promoter_holding": promoters,
        "promoter_change_1y": change(promoters, promoters_year_ago),
        "fii_holding": fiis,
        "fii_change_1y": change(fiis, fiis_year_ago),
        "dii_holding": _latest(holding, "DIIs"),
        "public_holding": _latest(holding, "Public"),
        "sales_cagr_5y": _range(growth, "Compounded Sales Growth", "5 Years"),
        "sales_cagr_10y": _range(growth, "Compounded Sales Growth", "10 Years"),
        "profit_cagr_5y": _range(growth, "Compounded Profit Growth", "5 Years"),
        "profit_cagr_10y": _range(growth, "Compounded Profit Growth", "10 Years"),
        "roe_5y": _range(growth, "Return on Equity", "5 Years"),
        "cfo_to_profit_5y": round(cfo / profit, 2) if cfo is not None and profit and profit > 0 else None,
        # A ratio Screener shows blank parses to an empty list.
        "screener_roce": next(iter((raw.get("ratios") or {}).get("ROCE") or []), None),
        "screener_roe": next(iter((raw.get("ratios") or {}).get("ROE") or []), None),
    }
