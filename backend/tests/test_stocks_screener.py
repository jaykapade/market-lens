"""Screener.in shortlist fetcher: parsing, derived metrics, opt-in and privacy."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.test_stocks import CSV, raw

from src import config, stocks
from src.api.main import create_app
from src.config import LLMSettings
from src.stocks import screener, store
from src.stocks.universe import parse_equity_list


def _table(periods, rows):
    head = "".join(f"<th>{p}</th>" for p in ["", *periods])
    body = "".join(
        f'<tr><td class="text"><button>{label} <span>+</span></button></td>'
        + "".join(f"<td>{v}</td>" for v in values)
        + "</tr>"
        for label, values in rows.items()
    )
    return f'<table class="data-table"><tr>{head}</tr>{body}</table>'


QUARTERS = ["Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026"]
YEARS = ["Mar 2021", "Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026", "TTM"]

PAGE = f"""
<ul id="top-ratios">
  <li><span class="name">Market Cap</span><span class="value">₹ <span class="number">1,234</span> Cr.</span></li>
  <li><span class="name">High / Low</span><span class="value">₹ <span class="number">300</span> / <span class="number">200</span></span></li>
  <li><span class="name">ROCE</span><span class="value"><span class="number">25.5</span> %</span></li>
</ul>
<section id="analysis"><div class="pros"><ul><li>Debt free</li></ul></div>
<div class="cons"><ul><li>Expensive</li></ul></div></section>
<section id="quarters">{_table(QUARTERS[:2], {"Sales": ["100", "110"], "Operating Profit": ["20", "22"], "Net Profit": ["10", "11"], "Raw PDF": ["", ""]})}</section>
<section id="profit-loss">
{_table(YEARS, {"Sales": ["1,000", "1,100", "1,200", "1,300", "1,400", "1,500", "1,550"], "Operating Profit": ["200"] * 7, "Net Profit": ["100", "100", "100", "100", "100", "100", "105"]})}
<table class="ranges-table"><tr><th>Compounded Sales Growth</th></tr><tr><td>10 Years:</td><td></td></tr><tr><td>5 Years:</td><td>12%</td></tr></table>
<table class="ranges-table"><tr><th>Return on Equity</th></tr><tr><td>5 Years:</td><td>18%</td></tr></table>
</section>
<section id="cash-flow">{_table(YEARS[:6], {"Cash from Operating Activity": ["90", "90", "90", "90", "90", "90"]})}</section>
<section id="shareholding">{_table(QUARTERS, {"Promoters": ["60.00%", "59.50%", "59.00%", "58.50%", "58.00%"], "FIIs": ["10%", "11%", "12%", "13%", "14%"], "DIIs": ["5%"] * 5})}
{_table(["Mar 2020"], {"Promoters": ["70%"]})}</section>
"""


def test_parse_reads_ratios_tables_growth_and_pros_cons():
    parsed = screener.parse(PAGE)
    assert parsed["ratios"]["Market Cap"] == [1234.0]
    assert parsed["ratios"]["High / Low"] == [300.0, 200.0]
    quarters = parsed["tables"]["quarters"]
    assert quarters["periods"] == QUARTERS[:2]
    assert quarters["rows"]["Sales"] == [100.0, 110.0]
    assert "Raw PDF" not in quarters["rows"]
    # The first (quarterly) shareholding table wins over the yearly one.
    assert parsed["tables"]["shareholding"]["rows"]["Promoters"][0] == 60.0
    assert parsed["growth"]["Compounded Sales Growth"] == {"10 Years": None, "5 Years": 12.0}
    assert parsed["pros"] == ["Debt free"] and parsed["cons"] == ["Expensive"]


def test_derive_shareholding_trend_growth_and_cash_quality():
    metrics = screener.derive(screener.parse(PAGE))
    assert metrics["promoter_holding"] == 58.0
    assert metrics["promoter_change_1y"] == -2.0  # 4 quarters back
    assert metrics["fii_change_1y"] == 4.0
    assert metrics["sales_cagr_5y"] == 12.0 and metrics["sales_cagr_10y"] is None
    assert metrics["roe_5y"] == 18.0
    assert metrics["cfo_to_profit_5y"] == 0.9  # 450 / 500, TTM excluded
    assert metrics["screener_roce"] == 25.5


def test_derive_no_promoter_group_is_zero_not_missing():
    page = PAGE.replace("Promoters", "Government")
    assert screener.derive(screener.parse(page))["promoter_holding"] == 0.0


def test_fetch_falls_back_to_standalone():
    class Response:
        def __init__(self, text):
            self.status_code, self.text = 200, text

        def raise_for_status(self):
            pass

    class Session:
        headers: dict = {}
        urls: list = []

        def get(self, url, timeout):
            self.urls.append(url)
            return Response("<html></html>" if "consolidated" in url else PAGE)

    session = Session()
    data = screener.fetch("GOODCO", session=session)
    assert data["consolidated"] is False
    assert session.urls[-1].endswith("/company/GOODCO/")


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SCREENER_ENABLED", True)
    path = tmp_path / "s.db"
    store.upsert_universe(parse_equity_list(CSV), db_path=path)
    stocks.refresh(fetch=lambda s: raw(), delay_seconds=0, db_path=path)
    return path


def test_refresh_screener_is_opt_in(db_path, monkeypatch):
    monkeypatch.setattr(config, "SCREENER_ENABLED", False)
    with pytest.raises(stocks.ScreenerDisabled):
        stocks.refresh_screener(fetch=lambda s: {}, db_path=db_path)


def test_refresh_screener_fetches_shortlist_only(db_path):
    fetched = []

    def fetch(symbol):
        fetched.append(symbol)
        return screener.parse(PAGE)

    shortlist = stocks.shortlist(limit=1, db_path=db_path)
    assert len(shortlist) == 1
    result = stocks.refresh_screener(limit=1, fetch=fetch, delay_seconds=0, db_path=db_path)
    assert result.fetched == 1 and fetched == shortlist

    merged = {s["symbol"]: s for s in stocks.load(personal=True, db_path=db_path)}
    assert merged[shortlist[0]]["promoter_holding"] == 58.0  # replaces Yahoo's insider %
    public = {s["symbol"]: s for s in stocks.load(personal=False, db_path=db_path)}
    assert public[shortlist[0]]["promoter_holding"] == 60.0  # Yahoo
    assert "roe_5y" not in public[shortlist[0]]


@pytest.fixture
def client(db_path):
    stocks.refresh_screener(
        symbols=["GOODCO"], fetch=lambda s: screener.parse(PAGE), delay_seconds=0, db_path=db_path
    )
    app = create_app(db_path=db_path, api_token="t", llm_settings=LLMSettings())
    with TestClient(app) as test_client:
        yield test_client


PERSONAL = {"X-API-Token": "t", "X-Personal-Data": "1"}


def test_api_hides_screener_data_without_personal_access(client):
    for headers in ({}, {"X-Personal-Data": "1"}, {"X-API-Token": "t"}):
        meta = client.get("/api/stocks/meta", headers=headers).json()
        assert meta["personal"] is False
        assert "roe_5y" not in {f["key"] for f in meta["fields"]}
        assert "cash_quality" not in {p["key"] for p in meta["presets"]}
        detail = client.get("/api/stocks/GOODCO", headers=headers).json()
        assert detail["screener"] is None and detail["statements_source"] == "yahoo"
        assert detail["metrics"]["roe_5y"] is None
        page = client.get("/api/stocks", params={"f": "roe_5y>0"}, headers=headers).json()
        assert page["total"] == 0


def test_api_shows_screener_data_to_the_owner(client):
    meta = client.get("/api/stocks/meta", headers=PERSONAL).json()
    assert meta["personal"] is True and meta["coverage"]["screener"] == 1
    assert "cash_quality" in {p["key"] for p in meta["presets"]}

    detail = client.get("/api/stocks/GOODCO", headers=PERSONAL).json()
    assert detail["metrics"]["roe_5y"] == 18.0
    assert detail["screener"]["shareholding"]["rows"]["Promoters"][-1] == 58.0
    assert detail["screener"]["pros"] == ["Debt free"]
    assert detail["statements_source"] == "screener"
    assert [p["period"] for p in detail["annual"]][-1] == "2026-03-31"  # TTM skipped
    assert detail["quarterly"][0]["period"] == "2025-06-30"

    page = client.get("/api/stocks", params={"f": "roe_5y>0"}, headers=PERSONAL).json()
    assert [s["symbol"] for s in page["items"]] == ["GOODCO"]


def test_blank_ratio_and_bad_page_do_not_stop_the_run(tmp_path):
    from src.stocks import screener as scr

    page = scr.parse(PAGE)
    page["ratios"]["ROCE"] = []  # Screener shows the ratio blank
    assert scr.derive(page)["screener_roce"] is None

    db_path = tmp_path / "s.db"
    store.upsert_universe(parse_equity_list(CSV), db_path=db_path)
    stocks.refresh(fetch=lambda s: raw(), delay_seconds=0, db_path=db_path)

    def fetch(symbol):
        return {"ratios": None, "tables": "broken"} if symbol == "GOODCO" else scr.parse(PAGE)

    result = stocks.refresh_screener(
        symbols=["GOODCO", "WEAKCO"], fetch=fetch, delay_seconds=0, db_path=db_path
    )
    assert [s for s, _ in result.failed] == ["GOODCO"]
