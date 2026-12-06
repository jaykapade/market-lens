"""Annual and quarterly results as oldest-first points in ₹ crore.

Used by the stock page API and by AI research, from Yahoo's statements or,
for the personal shortlist, Screener.in's longer history.
"""

from __future__ import annotations

import calendar
from typing import Any

Point = dict[str, Any]  # {period, revenue_cr, operating_income_cr, net_income_cr}


def yahoo_periods(periods: list[str] | None, rows: dict[str, list] | None) -> list[Point]:
    """Yahoo statement columns (newest first, rupees) as oldest-first crore points."""

    rows = rows or {}

    def crore(row: str, index: int) -> float | None:
        values = rows.get(row) or []
        value = values[index] if index < len(values) else None
        return None if value is None else round(value / 1e7, 0)

    points = [
        {
            "period": period,
            "revenue_cr": crore("Total Revenue", i),
            "operating_income_cr": crore("Operating Income", i),
            "net_income_cr": crore("Net Income", i),
        }
        for i, period in enumerate(periods or [])
    ]
    return [
        p for p in reversed(points) if p["revenue_cr"] is not None or p["net_income_cr"] is not None
    ]


def period_date(label: str) -> str | None:
    """Screener's "Mar 2025" as the month's last day, "2025-03-31"."""

    parts = label.split()
    months = list(calendar.month_abbr)
    if len(parts) != 2 or parts[0] not in months or not parts[1].isdigit():
        return None
    year, month = int(parts[1]), months.index(parts[0])
    return f"{year:04d}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}"


def screener_periods(table: dict | None) -> list[Point]:
    """Screener statement columns (already crore, oldest first), skipping TTM.

    Banks report "Revenue" and "Financing Profit" instead of "Sales" and
    "Operating Profit".
    """

    if not table:
        return []
    rows = table.get("rows") or {}
    revenue = "Sales" if "Sales" in rows else "Revenue"
    operating = "Operating Profit" if "Operating Profit" in rows else "Financing Profit"

    def value(row: str, index: int) -> float | None:
        values = rows.get(row) or []
        return values[index] if index < len(values) else None

    points = []
    for i, label in enumerate(table.get("periods") or []):
        period = period_date(label)
        if period is None:
            continue
        point = {
            "period": period,
            "revenue_cr": value(revenue, i),
            "operating_income_cr": value(operating, i),
            "net_income_cr": value("Net Profit", i),
        }
        if point["revenue_cr"] is not None or point["net_income_cr"] is not None:
            points.append(point)
    return points


def results(
    yahoo_raw: dict[str, Any] | None, screener_raw: dict[str, Any] | None
) -> tuple[list[Point], list[Point], str]:
    """``(annual, quarterly, source)``: Screener's when it has the longer history."""

    yahoo_raw = yahoo_raw or {}
    annual = yahoo_periods(yahoo_raw.get("income_years"), yahoo_raw.get("income"))
    quarterly = yahoo_periods(yahoo_raw.get("quarter_years"), yahoo_raw.get("quarterly"))
    if screener_raw:
        tables = screener_raw.get("tables") or {}
        long_annual = screener_periods(tables.get("profit-loss"))
        if len(long_annual) > len(annual):
            return long_annual, screener_periods(tables.get("quarters")) or quarterly, "screener"
    return annual, quarterly, "yahoo"
