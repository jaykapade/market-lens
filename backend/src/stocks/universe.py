"""NSE listed-equity universe from the exchange's public ``EQUITY_L.csv``.

Only the EQ (normal) and BE (trade-for-trade) series are kept; BZ and others
are suspended or non-compliant names that a screener should not suggest.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime

from src import config
from src.utils.http import create_session

SERIES = frozenset({"EQ", "BE"})


@dataclass(frozen=True)
class ListedStock:
    symbol: str
    name: str
    series: str
    isin: str | None
    listing_date: str | None  # ISO date
    face_value: float | None


def _iso_date(value: str) -> str | None:
    try:
        return datetime.strptime(value.strip(), "%d-%b-%Y").date().isoformat()  # noqa: DTZ007 - calendar date
    except ValueError:
        return None


def _float(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def parse_equity_list(text: str) -> list[ListedStock]:
    """Parse NSE's CSV (headers carry stray leading spaces)."""

    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    stocks: list[ListedStock] = []
    for raw in reader:
        row = {key.strip(): (value or "").strip() for key, value in raw.items() if key}
        series = row.get("SERIES", "")
        symbol = row.get("SYMBOL", "")
        if series not in SERIES or not symbol:
            continue
        stocks.append(
            ListedStock(
                symbol=symbol,
                name=row.get("NAME OF COMPANY") or symbol,
                series=series,
                isin=row.get("ISIN NUMBER") or None,
                listing_date=_iso_date(row.get("DATE OF LISTING", "")),
                face_value=_float(row.get("FACE VALUE", "")),
            )
        )
    return stocks


def fetch_equity_list() -> list[ListedStock]:
    session = create_session()
    # nsearchives rejects the default bot user agent.
    session.headers["User-Agent"] = "Mozilla/5.0"
    response = session.get(config.NSE_EQUITY_LIST_URL, timeout=config.REQUEST_TIMEOUT)
    response.raise_for_status()
    return parse_equity_list(response.text)
