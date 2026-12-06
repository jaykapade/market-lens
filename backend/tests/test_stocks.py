"""Stock screener: universe parsing, metrics, screen engine, refresh, API."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src import stocks
from src.api.main import create_app
from src.config import LLMSettings
from src.stocks import store
from src.stocks.metrics import cagr, derive
from src.stocks.screen import ScreenError, add_sector_pe, parse_filter, run_screen
from src.stocks.universe import parse_equity_list

CR = 1e7

CSV = """SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE
GOODCO,Good Company Limited,EQ,06-OCT-2008,5,1,INE000A01011,5
TFTCO,Trade For Trade Ltd,BE,03-MAY-1995,10,1,INE000B01011,10
BADCO,Suspended Ltd,BZ,01-JAN-2000,10,1,INE000C01011,10
"""


def raw(
    *,
    price=100.0,
    industry="Software",
    sector="Technology",
    revenue=(1000, 900, 800, 700),
    net=(150, 120, 100, 80),
    ebit=(200, 170, 150, 120),
    unusual=None,
    interest=(10, 10, 10, 10),
    equity=(1000, 900),
    debt=(200,),
    assets=(2000,),
    current_liabilities=(500,),
):
    income = {
        "Total Revenue": [v * CR for v in revenue],
        "Net Income": [v * CR for v in net],
        "EBIT": [v * CR for v in ebit],
        "Operating Income": [v * CR for v in ebit],
        "Interest Expense": [v * CR for v in interest],
    }
    if unusual is not None:
        income["Total Unusual Items"] = [unusual * CR]
    return {
        "info": {
            "currentPrice": price,
            "marketCap": 5000 * CR,
            "trailingPE": 20.0,
            "priceToBook": 3.0,
            "dividendRate": 2.0,
            "fiftyTwoWeekHigh": 125.0,
            "52WeekChange": 0.3,
            "heldPercentInsiders": 0.6,
            "sector": sector,
            "industry": industry,
        },
        "income_years": ["2026-03-31", "2025-03-31", "2024-03-31", "2023-03-31"],
        "income": income,
        "balance_years": ["2026-03-31", "2025-03-31"],
        "balance": {
            "Stockholders Equity": [v * CR for v in equity],
            "Total Debt": [v * CR for v in debt],
            "Total Assets": [v * CR for v in assets],
            "Current Liabilities": [v * CR for v in current_liabilities],
        },
    }


def test_parse_equity_list_keeps_eq_and_be_only():
    listed = parse_equity_list(CSV)
    assert [s.symbol for s in listed] == ["GOODCO", "TFTCO"]
    assert listed[0].listing_date == "2008-10-06"
    assert listed[0].face_value == 5.0


def test_cagr_needs_positive_ends():
    assert cagr(200, 100, 1) == pytest.approx(100)
    assert cagr(100, -5, 3) is None
    assert cagr(None, 100, 3) is None


def test_derive_computes_own_ratios():
    m = derive(raw())
    assert m["roce"] == pytest.approx(200 / 1500 * 100, abs=0.01)
    assert m["roe"] == pytest.approx(150 / 950 * 100, abs=0.01)
    assert m["debt_to_equity"] == 0.2
    assert m["interest_cover"] == 20.0
    assert m["profit_cagr_3y"] == pytest.approx(((150 / 80) ** (1 / 3) - 1) * 100, abs=0.01)
    assert m["peg"] == pytest.approx(20 / m["profit_cagr_3y"], abs=0.01)
    assert m["dividend_yield"] == 2.0
    assert m["from_52w_high"] == -20.0
    assert m["return_1y"] == 30.0
    assert m["market_cap_cr"] == 5000
    assert m["is_financial"] is False


def test_derive_strips_one_off_items_from_ebit():
    m = derive(raw(ebit=(1200, 170, 150, 120), unusual=1000))
    assert m["roce"] == pytest.approx(200 / 1500 * 100, abs=0.01)


def test_derive_blanks_meaningless_ratios_for_banks():
    m = derive(raw(industry="Banks - Regional", sector="Financial Services"))
    assert m["is_financial"] is True
    assert m["roce"] is None and m["debt_to_equity"] is None and m["interest_cover"] is None
    assert m["roe"] is not None


def test_derive_loss_maker_has_no_growth_or_peg():
    m = derive(raw(net=(-50, 120, 100, 80)))
    assert m["profit_cagr_3y"] is None
    assert m["peg"] is None


def test_parse_filter():
    assert str(parse_filter("roce >= 15")) == "roce>=15"
    with pytest.raises(ScreenError):
        parse_filter("nope>1")
    with pytest.raises(ScreenError):
        parse_filter("roce=15")


def stock(symbol, **metrics):
    return {"symbol": symbol, "name": f"{symbol} Ltd", "series": "EQ", **metrics}


def test_missing_values_fail_filters_and_sort_last():
    rows = [stock("A", roce=20), stock("B", roce=None), stock("C", roce=10)]
    assert [s["symbol"] for s in run_screen(rows, filters=["roce>5"]).items] == ["A", "C"]
    ordered = run_screen(rows, sort="roce", order="asc").items
    assert [s["symbol"] for s in ordered] == ["C", "A", "B"]


def test_financials_skip_non_applicable_conditions():
    rows = [
        stock("BANK", is_financial=True, debt_to_equity=None, roe=16),
        stock("CORP", is_financial=False, debt_to_equity=None, roe=16),
    ]
    result = run_screen(rows, filters=["debt_to_equity<0.5", "roe>15"])
    assert [s["symbol"] for s in result.items] == ["BANK"]


def test_sector_relative_pe_uses_industry_median():
    rows = [stock(f"S{i}", pe=pe, industry="Cement", sector="Materials") for i, pe in enumerate([10, 20, 30, 40, 50])]
    rows.append(stock("LONE", pe=15, industry="Rare", sector="Materials"))
    add_sector_pe(rows)
    assert rows[0]["sector_pe"] == 30 and rows[0]["pe_vs_sector"] == pytest.approx(0.33)
    # Too few industry peers: falls back to the sector median (6 priced stocks).
    assert rows[-1]["sector_pe"] == 25


def test_presets_and_errors():
    rows = [stock("A", roce=30, roe=30, debt_to_equity=0.1, profit_cagr_3y=20, market_cap_cr=1000)]
    result = run_screen(rows, preset="quality")
    assert result.total == 1 and result.sort == "roce"
    with pytest.raises(ScreenError):
        run_screen(rows, preset="nope")
    with pytest.raises(ScreenError):
        run_screen(rows, sort="nope")


def test_refresh_stores_metrics_and_keeps_data_on_failure(tmp_path):
    db_path = tmp_path / "s.db"
    store.upsert_universe(parse_equity_list(CSV), db_path=db_path)

    result = stocks.refresh(fetch=lambda s: raw(), delay_seconds=0, db_path=db_path)
    assert result.fetched == 2

    def boom(symbol):
        raise RuntimeError("blocked")

    result = stocks.refresh(fetch=boom, max_age_hours=0, delay_seconds=0, db_path=db_path)
    assert len(result.failed) == 2
    loaded = {s["symbol"]: s for s in store.load_stocks("yahoo", db_path=db_path)}
    assert loaded["GOODCO"]["roce"] is not None
    assert loaded["GOODCO"]["error"] == "blocked"

    # Fresh data is skipped unless asked.
    assert stocks.refresh(fetch=boom, delay_seconds=0, db_path=db_path).failed == []


def test_bulk_price_update_moves_valuation_but_not_statement_age(tmp_path):
    db_path = tmp_path / "s.db"
    store.upsert_universe(parse_equity_list(CSV), db_path=db_path)
    stocks.refresh(symbols=["GOODCO"], fetch=lambda s: raw(price=100.0), delay_seconds=0, db_path=db_path)
    before = {s["symbol"]: s for s in store.load_stocks("yahoo", db_path=db_path)}["GOODCO"]

    closes = [[f"w{i:02d}", 80.0] for i in range(52)] + [["now", 120.0]]
    asked = []

    def fake_prices(symbols):
        asked.extend(symbols)
        return {"GOODCO": closes, "NOTSTORED": closes}

    assert stocks.update_prices(fetch_prices=fake_prices, db_path=db_path) == 1
    assert asked == ["GOODCO"]  # never-fetched stocks have no statements to price
    after = {s["symbol"]: s for s in store.load_stocks("yahoo", db_path=db_path)}["GOODCO"]
    assert after["price"] == 120.0
    assert after["pe"] == pytest.approx(before["pe"] * 1.2)
    assert after["market_cap_cr"] == pytest.approx(before["market_cap_cr"] * 1.2)
    assert after["return_1y"] == pytest.approx(50.0)  # 80 -> 120
    assert after["from_52w_high"] == 0.0
    assert after["roce"] == before["roce"]
    assert after["fetched_at"] == before["fetched_at"]  # statements still due on schedule


def test_universe_marks_delisted_inactive(tmp_path):
    db_path = tmp_path / "s.db"
    store.upsert_universe(parse_equity_list(CSV), db_path=db_path)
    counts = store.upsert_universe(parse_equity_list(CSV)[:1], db_path=db_path)
    assert counts == {"total": 1, "added": 0, "delisted": 1}
    assert [s["symbol"] for s in store.load_stocks("yahoo", db_path=db_path)] == ["GOODCO"]


@pytest.fixture
def client(tmp_path):
    db_path = tmp_path / "api.db"
    store.upsert_universe(parse_equity_list(CSV), db_path=db_path)
    stocks.refresh(fetch=lambda s: raw(), delay_seconds=0, db_path=db_path)
    app = create_app(db_path=db_path, api_token="t", llm_settings=LLMSettings())
    with TestClient(app) as test_client:
        yield test_client


def test_api_list_meta_and_detail(client):
    page = client.get("/api/stocks", params={"f": ["roce>10"], "sort": "roe"}).json()
    assert page["total"] == 2 and page["filters"] == ["roce>10"]
    assert page["items"][0]["metrics"]["roce"] is not None

    meta = client.get("/api/stocks/meta").json()
    assert meta["coverage"]["with_data"] == 2
    assert {p["key"] for p in meta["presets"]} >= {"quality", "value"}

    detail = client.get("/api/stocks/goodco").json()
    assert detail["symbol"] == "GOODCO"
    assert detail["annual"][0]["period"] == "2023-03-31"
    assert detail["annual"][-1]["revenue_cr"] == 1000
    assert [p["symbol"] for p in detail["peers"]] == ["TFTCO"]


def test_api_errors(client):
    assert client.get("/api/stocks", params={"f": "bad"}).status_code == 400
    assert client.get("/api/stocks/NOPE").status_code == 404


def test_debt_free_preset_excludes_lenders():
    bank = {"symbol": "BANK", "name": "Bank", "is_financial": True, "roe": 15.0, "market_cap_cr": 9000.0}
    plain = {"symbol": "CO", "name": "Co", "debt_to_equity": 0.0, "roe": 15.0, "market_cap_cr": 9000.0}
    assert [s["symbol"] for s in run_screen([bank, plain], preset="debt_free").items] == ["CO"]
    # Other presets still judge lenders on the ratios that apply to them.
    assert run_screen([bank], filters=["debt_to_equity<=0.1", "roe>=12"]).total == 1
