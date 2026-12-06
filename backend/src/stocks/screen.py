"""Stock screen engine: field catalogue, presets and filter evaluation.

Filters are plain strings such as ``roce>15`` or ``debt_to_equity<=0.5`` so
the same text works in the CLI, query strings and saved presets.

Rules worth knowing:

* A missing value fails a filter. No data is never treated as a pass.
* For banks/NBFCs/insurers (``is_financial``), conditions on ROCE, debt/equity,
  interest cover and operating margin are skipped: those ratios are not
  meaningful for lenders (see :mod:`src.stocks.metrics`).
* ``pe_vs_sector`` is P/E divided by the median P/E of the stock's industry
  (or sector when the industry has fewer than :data:`MIN_PEERS` priced peers).
  Below 1 means cheaper than its peers.
"""

from __future__ import annotations

import operator
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from statistics import median
from typing import Any

from src.stocks.metrics import FINANCIAL_NA

MIN_PEERS = 5


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    unit: str  # "₹", "₹ Cr", "%", "x"
    better: str | None  # "high", "low" or None
    description: str
    # "core" comes from Yahoo for every stock; "screener" only for the
    # shortlist fetched from Screener.in (blank, so failing, for the rest).
    group: str = "core"


FIELDS: dict[str, Field] = {
    f.key: f
    for f in (
        Field("price", "Price", "₹", None, "Last traded price."),
        Field("market_cap_cr", "Market cap", "₹ Cr", None, "Market capitalisation in crore."),
        Field("pe", "P/E", "x", "low", "Price / trailing 12-month earnings. Blank for loss-makers."),
        Field("pe_vs_sector", "P/E vs sector", "x", "low", "P/E divided by the industry median P/E. Below 1 = cheaper than peers."),
        Field("pb", "P/B", "x", "low", "Price / book value per share."),
        Field("roe", "ROE", "%", "high", "Net profit / average shareholders' equity, latest year."),
        Field("roce", "ROCE", "%", "high", "EBIT / (total assets − current liabilities), latest year. Not shown for banks."),
        Field("debt_to_equity", "Debt / equity", "x", "low", "Total debt / shareholders' equity. Not shown for banks."),
        Field("interest_cover", "Interest cover", "x", "high", "EBIT / interest expense. Blank when there is no interest. Not shown for banks."),
        Field("revenue_cagr_3y", "Sales CAGR 3y", "%", "high", "Compound annual revenue growth over the last 3 fiscal years."),
        Field("profit_cagr_3y", "Profit CAGR 3y", "%", "high", "Compound annual net-profit growth over 3 fiscal years. Blank if either end is a loss."),
        Field("peg", "PEG", "x", "low", "P/E divided by 3-year profit CAGR. Below 1 is often read as growth at a fair price."),
        Field("operating_margin", "Operating margin", "%", "high", "Operating income / revenue, latest year. Not shown for banks."),
        Field("net_margin", "Net margin", "%", "high", "Net profit / revenue, latest year."),
        Field("dividend_yield", "Dividend yield", "%", "high", "Annual dividend / price."),
        Field("promoter_holding", "Promoter holding", "%", "high", "Promoter stake from Screener.in for shortlisted stocks, else Yahoo's insider holding (≈ promoters)."),
        Field("from_52w_high", "From 52w high", "%", "high", "How far the price is below its 52-week high (0 = at the high)."),
        Field("return_1y", "1y return", "%", "high", "Price change over the last 52 weeks."),
        Field("promoter_change_1y", "Promoter Δ 1y", "%", "high", "Change in promoter stake over 4 quarters, in percentage points. Negative = promoters selling.", "screener"),
        Field("fii_holding", "FII holding", "%", None, "Foreign institutional holding, latest quarter.", "screener"),
        Field("fii_change_1y", "FII Δ 1y", "%", "high", "Change in FII stake over 4 quarters, in percentage points.", "screener"),
        Field("dii_holding", "DII holding", "%", None, "Domestic institutional (mutual funds, insurers) holding, latest quarter.", "screener"),
        Field("sales_cagr_5y", "Sales CAGR 5y", "%", "high", "Compounded sales growth over 5 years (Screener.in).", "screener"),
        Field("profit_cagr_5y", "Profit CAGR 5y", "%", "high", "Compounded profit growth over 5 years (Screener.in).", "screener"),
        Field("sales_cagr_10y", "Sales CAGR 10y", "%", "high", "Compounded sales growth over 10 years (Screener.in).", "screener"),
        Field("profit_cagr_10y", "Profit CAGR 10y", "%", "high", "Compounded profit growth over 10 years (Screener.in).", "screener"),
        Field("roe_5y", "ROE 5y avg", "%", "high", "Average return on equity over 5 years (Screener.in).", "screener"),
        Field("cfo_to_profit_5y", "Cash / profit 5y", "x", "high", "Operating cash flow ÷ net profit, summed over 5 years. Below ~0.8 means profits are not turning into cash.", "screener"),
    )
}


@dataclass(frozen=True)
class Preset:
    key: str
    label: str
    description: str
    filters: tuple[str, ...]
    sort: str
    order: str = "desc"
    # False when the preset's point is a ratio that is skipped for lenders
    # (e.g. "debt-free"): banks/NBFCs/insurers are then excluded, not waved through.
    financials: bool = True


PRESETS: dict[str, Preset] = {
    p.key: p
    for p in (
        Preset(
            "quality",
            "Quality compounders",
            "High return on capital, low debt, steady profit growth.",
            ("roce>=15", "roe>=15", "debt_to_equity<=0.5", "profit_cagr_3y>=10", "market_cap_cr>=500"),
            "roce",
        ),
        Preset(
            "value",
            "Value",
            "Cheaper than industry peers on P/E while still profitable and not over-borrowed.",
            ("pe_vs_sector<=0.8", "pb<=3", "roe>=12", "debt_to_equity<=1", "market_cap_cr>=500"),
            "pe_vs_sector",
            "asc",
        ),
        Preset(
            "growth",
            "Growth",
            "Fast-growing sales and profit with decent returns.",
            ("revenue_cagr_3y>=15", "profit_cagr_3y>=20", "roe>=15", "market_cap_cr>=500"),
            "profit_cagr_3y",
        ),
        Preset(
            "garp",
            "Growth at a reasonable price",
            "PEG below 1.5 with good returns on capital.",
            ("peg<=1.5", "roce>=15", "profit_cagr_3y>=15", "market_cap_cr>=500"),
            "peg",
            "asc",
        ),
        Preset(
            "dividend",
            "Dividend",
            "Yield above 2% from companies that are not stretched.",
            ("dividend_yield>=2", "roe>=10", "debt_to_equity<=1", "market_cap_cr>=500"),
            "dividend_yield",
        ),
        Preset(
            "debt_free",
            "Debt-free",
            "Little or no borrowing and profitable.",
            ("debt_to_equity<=0.1", "roe>=12", "market_cap_cr>=500"),
            "roe",
            financials=False,
        ),
        Preset(
            "cash_quality",
            "Cash-backed quality",
            "Shortlist only (Screener.in data): high returns for 5 years, profits that turn into cash, promoters not selling.",
            ("roce>=15", "roe_5y>=15", "cfo_to_profit_5y>=0.8", "promoter_change_1y>=-2", "debt_to_equity<=0.5"),
            "roe_5y",
        ),
        Preset(
            "momentum",
            "Near 52-week high",
            "Strong 1-year move and trading close to the high.",
            ("from_52w_high>=-10", "return_1y>=25", "market_cap_cr>=500"),
            "return_1y",
        ),
    )
}

_OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt}
_FILTER_RE = re.compile(r"^\s*([a-z0-9_]+)\s*(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)\s*$")


class ScreenError(ValueError):
    """Bad filter, sort field or preset name (a 400 for the API)."""


@dataclass(frozen=True)
class Condition:
    field: str
    op: str
    value: float

    def __str__(self) -> str:
        return f"{self.field}{self.op}{self.value:g}"

    def matches(self, stock: dict[str, Any]) -> bool:
        if stock.get("is_financial") and self.field in FINANCIAL_NA:
            return True
        actual = stock.get(self.field)
        return actual is not None and _OPS[self.op](actual, self.value)


def parse_filter(text: str) -> Condition:
    match = _FILTER_RE.match(text)
    if not match:
        raise ScreenError(f"Bad filter {text!r}; use e.g. roce>15 or pe<=20.")
    key, op, value = match.groups()
    if key not in FIELDS:
        raise ScreenError(f"Unknown field {key!r}. Fields: {', '.join(FIELDS)}.")
    return Condition(key, op, float(value))


def add_sector_pe(stocks: list[dict[str, Any]]) -> None:
    """Set ``sector_pe`` (peer median) and ``pe_vs_sector`` on every stock."""

    by_industry: dict[str, list[float]] = defaultdict(list)
    by_sector: dict[str, list[float]] = defaultdict(list)
    for stock in stocks:
        if stock.get("pe"):
            if stock.get("industry"):
                by_industry[stock["industry"]].append(stock["pe"])
            if stock.get("sector"):
                by_sector[stock["sector"]].append(stock["pe"])

    for stock in stocks:
        peers = by_industry.get(stock.get("industry") or "", [])
        if len(peers) < MIN_PEERS:
            peers = by_sector.get(stock.get("sector") or "", [])
        sector_pe = median(peers) if len(peers) >= MIN_PEERS else None
        stock["sector_pe"] = round(sector_pe, 2) if sector_pe else None
        stock["pe_vs_sector"] = (
            round(stock["pe"] / sector_pe, 2) if sector_pe and stock.get("pe") else None
        )


@dataclass
class ScreenResult:
    total: int
    items: list[dict[str, Any]]
    filters: list[str] = field(default_factory=list)
    sort: str = "market_cap_cr"
    order: str = "desc"


def run_screen(
    stocks: list[dict[str, Any]],
    *,
    preset: str | None = None,
    filters: list[str] | None = None,
    q: str | None = None,
    sector: str | None = None,
    sort: str | None = None,
    order: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ScreenResult:
    """Filter, sort and page ``stocks`` (as returned by ``store.load_stocks``)."""

    chosen = None
    if preset:
        chosen = PRESETS.get(preset)
        if chosen is None:
            raise ScreenError(f"Unknown preset {preset!r}. Presets: {', '.join(PRESETS)}.")
    conditions = [parse_filter(f) for f in (*(chosen.filters if chosen else ()), *(filters or ()))]

    sort = sort or (chosen.sort if chosen else "market_cap_cr")
    order = order or (chosen.order if chosen else "desc")
    if sort not in FIELDS and sort not in {"symbol", "name"}:
        raise ScreenError(f"Unknown sort field {sort!r}.")
    if order not in {"asc", "desc"}:
        raise ScreenError("order must be asc or desc.")

    add_sector_pe(stocks)
    needle = (q or "").strip().lower()
    matched = [
        stock
        for stock in stocks
        if (not sector or stock.get("sector") == sector)
        and (
            not needle
            or needle in stock["symbol"].lower()
            or needle in (stock.get("name") or "").lower()
        )
        and all(condition.matches(stock) for condition in conditions)
        and (chosen is None or chosen.financials or not stock.get("is_financial"))
    ]

    # Missing values always sort last, whichever the direction.
    present = [s for s in matched if s.get(sort) is not None]
    missing = [s for s in matched if s.get(sort) is None]
    present.sort(key=lambda s: s[sort], reverse=order == "desc")
    ordered = present + sorted(missing, key=lambda s: -(s.get("market_cap_cr") or 0))

    return ScreenResult(
        total=len(ordered),
        items=ordered[offset : offset + limit],
        filters=[str(c) for c in conditions],
        sort=sort,
        order=order,
    )


def uses_screener(preset: Preset) -> bool:
    """True when a preset needs Screener.in fields (so it cannot build the shortlist)."""

    return any(
        FIELDS[parse_filter(f).field].group == "screener" for f in preset.filters
    )


def catalogue() -> dict[str, Any]:
    """Fields and presets, for the API's meta endpoint."""

    return {
        "fields": [asdict(f) for f in FIELDS.values()],
        "presets": [asdict(p) for p in PRESETS.values()],
    }
