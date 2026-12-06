"""Stock AI research: our numbers first, web only for gaps, personal runs private."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient
from tests.test_research import ScriptedCLI, settings
from tests.test_stocks import CSV, raw
from tests.test_stocks_screener import PAGE, PERSONAL

from src import config, stocks
from src.api.main import create_app
from src.llm import LLMClient
from src.research import ResearchError
from src.stocks import screener, store
from src.stocks.research import (
    StockResearchJobs,
    known_facts,
    run_stock_research,
    search_list,
)
from src.stocks.universe import parse_equity_list


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SCREENER_ENABLED", True)
    path = tmp_path / "r.db"
    store.upsert_universe(parse_equity_list(CSV), db_path=path)
    stocks.refresh(fetch=lambda s: raw(), delay_seconds=0, db_path=path)
    return path


def _stock(db_path, symbol="GOODCO", personal=False):
    rows = stocks.load(personal=personal, db_path=db_path)
    return next(s for s in rows if s["symbol"] == symbol), rows


def test_known_facts_cover_our_numbers_peers_and_screens(db_path):
    stock, rows = _stock(db_path)
    facts = known_facts(stock, stocks=rows, yahoo_raw=store.get_raw("GOODCO", "yahoo", db_path=db_path), screener_raw=None)
    claims = {f["claim"]: f for f in facts}
    assert claims["ROCE"]["value"].endswith("%")
    assert claims["Revenue by fiscal year (₹ Cr)"]["value"].startswith("FY")
    assert any(c.startswith("Peer TFTCO") for c in claims)
    assert "This app's rule-based screens passed" in claims
    assert "Insider holding (Yahoo; approximates promoters)" in claims
    assert not any("shareholding by quarter" in c for c in claims)


def test_search_list_asks_only_for_gaps(db_path):
    stock, _ = _stock(db_path)
    items = search_list(stock)
    assert any(i.startswith("shareholding pattern") for i in items)  # no Screener data
    assert not any(i.startswith("figures this app is missing") for i in items)
    stock = {**stock, "pe": None, "is_financial": True}
    items = search_list(stock)
    assert any("P/E" in i for i in items if i.startswith("figures"))
    assert any(i.startswith("bank/NBFC") for i in items)


def test_full_run_uses_our_facts_then_web_for_gaps(db_path):
    cli = ScriptedCLI()
    run_id = run_stock_research("goodco", client=LLMClient(settings(), runner=cli), db_path=db_path)
    run = store.latest_research("GOODCO", personal=False, db_path=db_path)
    assert run["id"] == run_id and run["status"] == "done" and run["personal"] == 0
    kinds = [o["kind"] for o in run["outputs"]]
    assert kinds[0] == "facts" and kinds[-1] == "h5"
    assert {"h1", "h2", "h3", "h4", "verification", "disputes"} <= set(kinds)

    pack = run["outputs"][0]["output"]
    ids = [f["id"] for f in pack["facts"]]
    assert ids[0] == "D1" and "W1" in ids
    assert pack["web_used"] is True and pack["searched_for"]

    gather_prompt = next(c["input"] for c in cli.calls if '"facts"' in (c["command"][c["command"].index("--json-schema") + 1] if "--json-schema" in c["command"] else ""))
    assert "do NOT search for these again" in gather_prompt
    assert "[D1]" in gather_prompt and "Search the web ONLY for" in gather_prompt
    assert any((c.get("input") or "").startswith("Stock: Good Company Limited") for c in cli.calls)


def test_no_web_analyses_our_numbers_only(db_path):
    cli = ScriptedCLI()
    run_stock_research("GOODCO", client=LLMClient(settings(), runner=cli), web=False, db_path=db_path)
    run = store.latest_research("GOODCO", personal=False, db_path=db_path)
    pack = run["outputs"][0]["output"]
    assert all(f["id"].startswith("D") for f in pack["facts"])
    h5 = run["outputs"][-1]["output"]
    assert any("web research skipped" in n for n in h5["notes"])


def test_failed_web_search_still_finishes_on_our_numbers(db_path):
    cli = ScriptedCLI(fail_on="gather")
    run_stock_research("GOODCO", client=LLMClient(settings(), runner=cli), db_path=db_path)
    run = store.latest_research("GOODCO", personal=False, db_path=db_path)
    assert run["status"] == "done"
    assert any("web research unavailable" in n for n in run["outputs"][-1]["output"]["notes"])


def test_refuses_unknown_unfetched_or_ai_off(db_path):
    client = LLMClient(settings(), runner=ScriptedCLI())
    with pytest.raises(ResearchError, match="not in the NSE list"):
        run_stock_research("NOPE", client=client, db_path=db_path)
    store.save_metrics("TFTCO", "yahoo", raw={}, metrics={}, db_path=db_path)
    with pytest.raises(ResearchError, match="No data"):
        run_stock_research("TFTCO", client=client, db_path=db_path)
    from src.config import LLMSettings

    with pytest.raises(ResearchError, match="disabled"):
        run_stock_research("GOODCO", client=LLMClient(LLMSettings()), db_path=db_path)


def test_personal_run_uses_screener_data_and_stays_private(db_path):
    stocks.refresh_screener(symbols=["GOODCO"], fetch=lambda s: screener.parse(PAGE), delay_seconds=0, db_path=db_path)
    run_stock_research("GOODCO", client=LLMClient(settings(), runner=ScriptedCLI()), personal=True, db_path=db_path)
    run = store.latest_research("GOODCO", personal=True, db_path=db_path)
    pack = run["outputs"][0]["output"]
    assert run["personal"] == 1 and pack["personal"] is True
    claims = [f["claim"] for f in pack["facts"]]
    assert "Promoters shareholding by quarter" in claims
    assert not any(i.startswith("shareholding pattern") for i in pack["searched_for"])
    assert store.latest_research("GOODCO", personal=False, db_path=db_path) is None


def _wait(client, path, headers=None):
    for _ in range(100):
        body = client.get(path, headers=headers).json()
        if body and body["status"] in {"done", "failed"}:
            return body
        time.sleep(0.05)
    raise AssertionError("research did not finish")


@pytest.fixture
def api(db_path):
    app = create_app(db_path=db_path, api_token="t", llm_settings=settings())
    app.state.llm = LLMClient(settings(), runner=ScriptedCLI())
    app.state.stock_research = StockResearchJobs(app.state.llm, db_path=db_path)
    with TestClient(app) as client:
        yield client


def test_research_endpoints(api):
    assert api.get("/api/stocks/GOODCO/research").json() is None
    assert api.post("/api/stocks/GOODCO/research").status_code == 401
    assert api.post("/api/stocks/NOPE/research", headers={"X-API-Token": "t"}).status_code == 404

    started = api.post("/api/stocks/GOODCO/research", headers={"X-API-Token": "t"})
    assert started.status_code == 202 and started.json()["status"] == "queued"
    done = _wait(api, "/api/stocks/GOODCO/research")
    assert done["status"] == "done" and done["personal"] is False
    assert done["outputs"][-1]["kind"] == "h5" and "gather" in done["stages"]


def test_picks_endpoint_shows_shortlist_and_verdict(api):
    before = api.get("/api/stocks/picks?limit=5").json()
    goodco = next(p for p in before if p["stock"]["symbol"] == "GOODCO")
    assert goodco["screens"] and goodco["verdict"] is None and goodco["research_status"] is None

    api.post("/api/stocks/GOODCO/research", headers={"X-API-Token": "t"})
    _wait(api, "/api/stocks/GOODCO/research")
    after = api.get("/api/stocks/picks?limit=5").json()
    goodco = next(p for p in after if p["stock"]["symbol"] == "GOODCO")
    assert goodco["verdict"] == "Watch" and goodco["research_status"] == "done"
    assert goodco["rank"] >= 1 and goodco["conclusion"]


def test_personal_research_hidden_from_others(api, db_path):
    stocks.refresh_screener(symbols=["GOODCO"], fetch=lambda s: screener.parse(PAGE), delay_seconds=0, db_path=db_path)
    assert api.post("/api/stocks/GOODCO/research", headers=PERSONAL).status_code == 202
    done = _wait(api, "/api/stocks/GOODCO/research", headers=PERSONAL)
    assert done["personal"] is True
    assert api.get("/api/stocks/GOODCO/research").json() is None


# --- Report + `stocks run` ----------------------------------------------------


def test_report_lists_picks_with_research(db_path):
    from src.stocks import digest

    run_stock_research("GOODCO", client=LLMClient(settings(), runner=ScriptedCLI()), personal=True, db_path=db_path)
    report = digest.build_report(limit=5, personal=True, db_path=db_path)
    symbols = [p.stock["symbol"] for p in report.picks]
    assert "GOODCO" in symbols
    pick = report.picks[symbols.index("GOODCO")]
    assert pick.screens and pick.research["verdict"] == "Watch"
    text, html = digest.render_text(report), digest.render_html(report)
    assert "AI: Watch" in text and "/stocks/GOODCO" in text
    assert "AI: Watch" in html and "<script" not in html
    assert "do not forward" in html  # personal report


def test_stocks_run_emails_only_email_to(db_path, monkeypatch, capsys):
    from src.main import main

    monkeypatch.setattr(config, "EMAIL_TO", "me@example.com")
    code = main(["--db-path", str(db_path), "stocks", "run", "--no-refresh", "--email", "--dry-run"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Would email" in out and "me@example.com" in out
    assert "Screener.in data left out" not in out

    monkeypatch.setattr(config, "EMAIL_TO", "me@example.com, friend@example.com")
    main(["--db-path", str(db_path), "stocks", "run", "--no-refresh", "--email", "--dry-run"])
    assert "Screener.in data left out" in capsys.readouterr().out
