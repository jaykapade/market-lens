"""Derive screener metrics from a source's raw payload (pure functions).

Percentages are stored as percents (15.2 means 15.2%). A metric that cannot
be computed honestly is ``None``, never 0: a missing value must fail a
filter rather than pass it by accident.

Banks, NBFCs and insurers borrow as their business, so ROCE, debt/equity,
interest cover and operating margin say nothing useful about them. Those are
``None`` for financials and ROE is the ratio to read instead.
"""

from __future__ import annotations

from typing import Any

FINANCIAL_INDUSTRIES = frozenset(
    {
        "Banks - Regional",
        "Banks - Diversified",
        "Credit Services",
        "Mortgage Finance",
        "Financial Conglomerates",
        "Insurance - Life",
        "Insurance - Diversified",
        "Insurance - Property & Casualty",
        "Insurance - Specialty",
        "Insurance - Reinsurance",
        "Insurance Brokers",
    }
)

FINANCIAL_NA = ("roce", "debt_to_equity", "interest_cover", "operating_margin")


def _positive(value: float | None) -> float | None:
    return value if value is not None and value > 0 else None


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or not denominator:
        return None
    return numerator / denominator


def _pct(value: float | None) -> float | None:
    return None if value is None else value * 100


def _round(value: float | None, digits: int = 2) -> float | None:
    return None if value is None else round(value, digits)


def _at(rows: dict[str, list], name: str, index: int = 0) -> float | None:
    values = rows.get(name) or []
    return values[index] if index < len(values) else None


def cagr(latest: float | None, earliest: float | None, years: int) -> float | None:
    """Compound annual growth in percent; ``None`` unless both ends are positive."""

    if latest is None or earliest is None or latest <= 0 or earliest <= 0 or years <= 0:
        return None
    return ((latest / earliest) ** (1 / years) - 1) * 100


def is_financial(industry: str | None) -> bool:
    return industry in FINANCIAL_INDUSTRIES


def derive(raw: dict[str, Any]) -> dict[str, Any]:
    info = raw.get("info") or {}
    income = raw.get("income") or {}
    balance = raw.get("balance") or {}

    price = info.get("currentPrice") or info.get("regularMarketPrice")

    revenue = _at(income, "Total Revenue")
    profit_row = (
        "Net Income Common Stockholders"
        if _at(income, "Net Income Common Stockholders") is not None
        else "Net Income"
    )
    net_income = _at(income, profit_row)
    interest = _at(income, "Interest Expense")
    ebit = _at(income, "EBIT")
    if ebit is None:
        ebit = _at(income, "Operating Income")
    if ebit is None and _at(income, "Pretax Income") is not None:
        ebit = _at(income, "Pretax Income") + (interest or 0)
    if ebit is not None:
        # One-off gains/losses (asset sales, write-offs) distort ROCE and cover.
        ebit -= _at(income, "Total Unusual Items") or 0

    equity = _at(balance, "Stockholders Equity")
    prior_equity = _at(balance, "Stockholders Equity", 1)
    avg_equity = (equity + prior_equity) / 2 if equity and prior_equity else equity
    assets = _at(balance, "Total Assets")
    current_liabilities = _at(balance, "Current Liabilities")
    capital_employed = (
        assets - current_liabilities
        if assets is not None and current_liabilities is not None
        else None
    )

    pe = _positive(info.get("trailingPE")) or _positive(
        _ratio(price, _positive(info.get("trailingEps")))
    )
    pb = _positive(info.get("priceToBook")) or _positive(
        _ratio(price, _positive(info.get("bookValue")))
    )

    profit_cagr = cagr(net_income, _at(income, profit_row, 3), 3)
    revenue_cagr = cagr(revenue, _at(income, "Total Revenue", 3), 3)
    high = info.get("fiftyTwoWeekHigh")
    change_1y = info.get("52WeekChange")

    metrics: dict[str, Any] = {
        "price": _round(price),
        "market_cap_cr": _round(_ratio(info.get("marketCap"), 1e7), 0),
        "pe": _round(pe),
        "pb": _round(pb),
        "roe": _round(_pct(_ratio(net_income, _positive(avg_equity)))),
        "roce": _round(_pct(_ratio(ebit, _positive(capital_employed)))),
        "debt_to_equity": _round(_ratio(_at(balance, "Total Debt"), _positive(equity))),
        "interest_cover": _round(_ratio(ebit, _positive(interest)), 1),
        "revenue_cagr_3y": _round(revenue_cagr),
        "profit_cagr_3y": _round(profit_cagr),
        "peg": _round(_ratio(pe, _positive(profit_cagr))),
        "operating_margin": _round(_pct(_ratio(_at(income, "Operating Income"), _positive(revenue)))),
        "net_margin": _round(_pct(_ratio(net_income, _positive(revenue)))),
        "dividend_yield": _round(_pct(_ratio(info.get("dividendRate"), _positive(price)))),
        "promoter_holding": _round(_pct(info.get("heldPercentInsiders")), 1),
        "from_52w_high": _round(_pct(_ratio(price, _positive(high))) - 100)
        if price and _positive(high)
        else None,
        "return_1y": _round(_pct(change_1y)),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "is_financial": is_financial(info.get("industry")),
        "fiscal_year_end": (raw.get("income_years") or [None])[0],
    }
    if metrics["is_financial"]:
        for key in FINANCIAL_NA:
            metrics[key] = None
    return metrics
